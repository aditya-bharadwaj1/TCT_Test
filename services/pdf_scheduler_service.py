import threading
import time
import os
from datetime import datetime, timedelta
from config.config_loader import load_config
from services import activity_log_service
from services.pdf_processing_service import PDFProcessingService
from services.call_processor_service import CallProcessorService
import logging
from flask import current_app
from services.activity_log_service import ActivityLogService
logger = logging.getLogger(__name__)

activity_log_service = ActivityLogService()
class PDFSchedulerService:
    """Unified Scheduler Service for both PDF/Fax and Call Recording processing"""

    def __init__(self, app=None):
        """Initialize scheduler with service architecture"""
        logger.info(
            "Initializing Enhanced PDFSchedulerService with Service Architecture"
        )
        self.config = load_config()
        self.app = app

        # Initialize the processing service
        self.pdf_processing_service = PDFProcessingService()
        self.call_processing_service = CallProcessorService()
        
        scheduler_config = self.config.get("SCHEDULER", {})

        # Get scheduler configuration
        pdf_config = self.config["PDF_PROCESSING"]["SCHEDULER"]
        self.pdf_polling_interval = pdf_config["POLLING_INTERVAL_SECONDS"]
        self.pdf_enabled = pdf_config.get("ENABLED", True)

        # Scheduler for call recording processing
        call_config = scheduler_config.get("CALL_PROCESSING", {})
        self.call_polling_interval = call_config.get(
            "POLLING_INTERVAL_SECONDS", 30
        )  # Default 30 seconds
        self.call_enabled = call_config.get("ENABLED", True)

        # Get provider and input type configuration
        self.enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
        self.enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]
        self.mismatch_handling = self.config["PDF_PROCESSING"]["MISMATCH_HANDLING"]

        # Enhanced scheduler state
        self.is_running = False
        self.pdf_thread = None  # Thread for PDF processing
        self.call_thread = None  # Thread for call processing
        self._stop_event = threading.Event()

        # Enhanced session statistics for both services
        self.session_stats = {
            "started_at": None,
            "cycles_completed": 0,
            # PDF processing stats (existing)
            "pdf": {
                "total_batches_processed": 0,
                "total_files_processed": 0,
                "total_files_failed": 0,
                "total_provider_mismatches": 0,
                "current_batch_id": None,
                "last_batch_summary": None,
                "provider_stats": {
                    provider: {"processed": 0, "failed": 0, "mismatches": 0}
                    for provider in self.enabled_providers
                },
                "input_type_stats": {
                    input_type: {"processed": 0, "failed": 0, "mismatches": 0}
                    for input_type in self.enabled_input_types
                },
                "combination_stats": {
                    f"{input_type}_{provider}": {
                        "processed": 0,
                        "failed": 0,
                        "mismatches": 0,
                    }
                    for input_type in self.enabled_input_types
                    for provider in self.enabled_providers
                },
            },
            # Call processing stats (new)
            "call_processing": {
                "total_batches_processed": 0,
                "total_files_processed": 0,
                "total_files_failed": 0,
                "current_batch_id": None,
                "last_batch_summary": None,
                "processing_stats": {
                    "total_runs": 0,
                    "successful_runs": 0,
                    "failed_runs": 0,
                    "fastest_run": float("inf"),
                    "slowest_run": 0,
                    "total_processing_time": 0,
                },
            },
        }
        logger.info(f"Enhanced Scheduler Service initialized with service architecture")
        logger.info(
            f"Input types: {self.enabled_input_types}, Providers: {self.enabled_providers}"
        )
        logger.info(
            f"Call Processing - Interval: {self.call_polling_interval}s, Enabled: {self.call_enabled}"
        )

    def start(self):
        """
        Start the enhanced scheduler with both PDF and Call processing
        """
        try:
            if self.is_running:
                return {
                    "success": False,
                    "message": "Enhanced scheduler is already running",
                    "status": "already_running",
                }

            logger.info("=== Starting Enhanced Scheduler (PDF + Call Processing) ===")

            # Test PDF API connections (existing logic)
            SKIP_PDF_API_TESTING = True  # Set to False when you want to test PDF API

            if SKIP_PDF_API_TESTING:
                logger.info("  SKIPPING PDF API TESTING DUE TO QUOTA LIMITS")
                pdf_api_test_results = []
                for input_type in self.enabled_input_types:
                    for provider in self.enabled_providers:
                        pdf_api_test_results.append(
                            {
                                "input_type": input_type,
                                "provider": provider,
                                "success": True,
                                "message": f"{input_type}/{provider} PDF API testing skipped for development",
                            }
                        )
            else:
                pdf_api_test_results = self._test_pdf_combinations()
                failed_combinations = [
                    f"{result['input_type']}/{result['provider']}"
                    for result in pdf_api_test_results
                    if not result["success"]
                ]
                if failed_combinations:
                    return {
                        "success": False,
                        "message": f'PDF API test failed for combinations: {", ".join(failed_combinations)}',
                        "status": "pdf_api_error",
                        "failed_combinations": failed_combinations,
                        "test_results": pdf_api_test_results,
                    }

            # Test Call processing service (new logic)
            call_api_test_results = self._test_call_processing()

            # Reset enhanced session statistics
            self.session_stats = {
                "started_at": datetime.now(),
                "cycles_completed": 0,
                "pdf": {
                    "total_batches_processed": 0,
                    "total_files_processed": 0,
                    "total_files_failed": 0,
                    "total_provider_mismatches": 0,
                    "current_batch_id": None,
                    "last_batch_summary": None,
                    "provider_stats": {
                        provider: {"processed": 0, "failed": 0, "mismatches": 0}
                        for provider in self.enabled_providers
                    },
                    "input_type_stats": {
                        input_type: {"processed": 0, "failed": 0, "mismatches": 0}
                        for input_type in self.enabled_input_types
                    },
                    "combination_stats": {
                        f"{input_type}_{provider}": {
                            "processed": 0,
                            "failed": 0,
                            "mismatches": 0,
                        }
                        for input_type in self.enabled_input_types
                        for provider in self.enabled_providers
                    },
                },
                "call_processing": {
                    "total_batches_processed": 0,
                    "total_files_processed": 0,
                    "total_files_failed": 0,
                    "current_batch_id": None,
                    "last_batch_summary": None,
                    "processing_stats": {
                        "total_runs": 0,
                        "successful_runs": 0,
                        "failed_runs": 0,
                        "fastest_run": float("inf"),
                        "slowest_run": 0,
                        "total_processing_time": 0,
                    },
                },
            }

            # Start enhanced scheduler threads
            self.is_running = True
            self._stop_event.clear()

            # Start PDF processing thread (existing logic)
            if self.pdf_enabled:
                self.pdf_thread = threading.Thread(
                    target=self._run_pdf_cycle, daemon=True
                )
                self.pdf_thread.start()
                logger.info("PDF processing thread started")

            # Start Call processing thread (new logic)
            if self.call_enabled:
                self.call_thread = threading.Thread(
                    target=self._run_call_cycle, daemon=True
                )
                self.call_thread.start()
                logger.info("  Call processing thread started")

            logger.info("  Enhanced Scheduler started successfully")
            return {
                "success": True,
                "message": "Enhanced scheduler started successfully (PDF + Call Processing)",
                "status": "running",
                "pdf_config": {
                    "enabled": self.pdf_enabled,
                    "enabled_providers": self.enabled_providers,
                    "enabled_input_types": self.enabled_input_types,
                    "polling_interval": self.pdf_polling_interval,
                    "providers": len(self.enabled_providers),
                    "input_types": len(self.enabled_input_types),
                    "total_combinations": len(self.enabled_providers)
                    * len(self.enabled_input_types),
                    "mismatch_handling": self.mismatch_handling,
                    "api_testing_skipped": SKIP_PDF_API_TESTING,
                },
                "call_config": {
                    "enabled": self.call_enabled,
                    "polling_interval": self.call_polling_interval,
                    "deepgram_available": bool(
                        self.call_processing_service.deepgram_api_key
                    ),
                    "gemini_available": bool(
                        self.call_processing_service.gemini_api_key
                    ),
                },
                "pdf_api_test_results": pdf_api_test_results,
                "call_api_test_results": call_api_test_results,
            }

        except Exception as e:
            logger.error(f"Error starting enhanced scheduler: {str(e)}")
            self.is_running = False
            return {
                "success": False,
                "message": f"Failed to start enhanced scheduler: {str(e)}",
                "status": "error",
            }

    def stop(self):
        """
        Stop the enhanced PDF processing scheduler

        Returns:
            dict: Enhanced scheduler stop result with comprehensive session summary
        """
        try:
            if not self.is_running:
                return {
                    'success': False,
                    'message': 'Scheduler is not running',
                    'status': 'not_running'
                }

            logger.info("=== Stopping Enhanced PDF Processing Scheduler ===")

            # Signal stop and wait for thread to finish
            self._stop_event.set()
            self.is_running = False

            if self.scheduler_thread and self.scheduler_thread.is_alive():
                self.scheduler_thread.join(timeout=30)

            # Calculate enhanced session summary
            session_duration = None
            if self.session_stats['started_at']:
                session_duration = (datetime.now() - self.session_stats['started_at']).total_seconds()

            logger.info(" Enhanced PDF Processing Scheduler stopped successfully")
            # 12. PDF SCHEDULER STOP - Add in stop_pdf_scheduler route
            # Add after successful scheduler stop:
            try:
                activity_log_service.log_user_activity(
                    user_id=1,
                    user_name='System',
                    action="PDF Scheduler stopped",
                    status="SUCCESS",
                    activity_type_id=60,  # SCH002 - PDF Scheduler stopped
                    comments=f"Scheduler stopped with status: stopped"
                )
            except Exception as e:
                logger.error(f"Failed to log scheduler stop: {str(e)}")
            return {
                'success': True,
                'message': 'Enhanced scheduler stopped successfully',
                'status': 'stopped',
                'session_summary': {
                    'duration_seconds': session_duration,
                    'cycles_completed': self.session_stats['cycles_completed'],
                    'total_batches_processed': self.session_stats['total_batches_processed'],
                    'total_files_processed': self.session_stats['total_files_processed'],
                    'total_files_failed': self.session_stats['total_files_failed'],
                    'total_provider_mismatches': self.session_stats['total_provider_mismatches'],
                    'last_batch_id': self.session_stats['current_batch_id'],
                    'provider_breakdown': self.session_stats['provider_stats'],
                    'input_type_breakdown': self.session_stats['input_type_stats'],
                    'combination_breakdown': self.session_stats['combination_stats'],
                    'last_batch_summary': self.session_stats['last_batch_summary']
                }
            }

        except Exception as e:
            logger.error(f"Error stopping enhanced scheduler: {str(e)}")
            return {
                'success': False,
                'message': f'Failed to stop enhanced scheduler: {str(e)}',
                'status': 'error'
            }

    def get_status(self):
        """
        Get current scheduler status with enhanced information for both services
        """
        try:
            # Calculate uptime
            uptime_seconds = None
            if self.is_running and self.session_stats["started_at"]:
                uptime_seconds = (
                    datetime.now() - self.session_stats["started_at"]
                ).total_seconds()

            # Get enhanced database statistics for PDF
            pdf_db_stats = {}
            try:
                if self.app:
                    with self.app.app_context():
                        pdf_db_stats = self.pdf_processing_service.get_statistics()
                else:
                    pdf_db_stats = self.pdf_processing_service.get_statistics()
            except Exception as e:
                logger.warning(f"Could not get PDF database stats: {str(e)}")
                pdf_db_stats = {"error": str(e)}

            # Get Call processing statistics
            call_processing_stats = (
                self.call_processing_service.get_processing_statistics()
            )

            status_info = {
                "scheduler": {
                    "is_running": self.is_running,
                    "status": "running" if self.is_running else "stopped",
                    "services": {
                        "pdf_processing": {
                            "enabled": self.pdf_enabled,
                            "polling_interval": self.pdf_polling_interval,
                            "thread_alive": (
                                self.pdf_thread.is_alive() if self.pdf_thread else False
                            ),
                        },
                        "call_processing": {
                            "enabled": self.call_enabled,
                            "polling_interval": self.call_polling_interval,
                            "thread_alive": (
                                self.call_thread.is_alive()
                                if self.call_thread
                                else False
                            ),
                        },
                    },
                },
                "session_stats": {
                    "started_at": (
                        self.session_stats["started_at"].isoformat()
                        if self.session_stats["started_at"]
                        else None
                    ),
                    "uptime_seconds": uptime_seconds,
                    "cycles_completed": self.session_stats["cycles_completed"],
                    "pdf_processing": self.session_stats["pdf"],
                    "call_processing": self.session_stats["call_processing"],
                },
                "database_stats": {
                    "pdf_processing": pdf_db_stats,
                    "call_processing": call_processing_stats,
                },
            }

            return {"success": True, "data": status_info}

        except Exception as e:
            logger.error(f"Error getting enhanced scheduler status: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get enhanced status: {str(e)}",
            }

    def _run_pdf_cycle(self):
        """
        PDF processing cycle (existing logic from their scheduler)
        """
        logger.info("PDF processing cycle started")

        while self.is_running and not self._stop_event.is_set():
            try:
                cycle_start_time = datetime.now()
                logger.debug(f"Starting PDF processing cycle")

                # Process one complete batch using the PDF service
                if self.app:
                    with self.app.app_context():
                        batch_result = self.pdf_processing_service.process_batch()
                else:
                    batch_result = self.pdf_processing_service.process_batch()

                # Update PDF session statistics (existing logic)
                if batch_result.get("success"):
                    # Update batch tracking
                    if batch_result.get("batch_run_id"):
                        self.session_stats["pdf"]["current_batch_id"] = batch_result[
                            "batch_run_id"
                        ]
                        self.session_stats["pdf"]["total_batches_processed"] += 1

                    # Update overall stats
                    files_processed = batch_result.get("files_processed", 0)
                    files_failed = batch_result.get("files_failed", 0)

                    self.session_stats["pdf"][
                        "total_files_processed"
                    ] += files_processed
                    self.session_stats["pdf"]["total_files_failed"] += files_failed

                    # Update provider-specific stats (existing logic)
                    provider_summary = batch_result.get("provider_summary", {})
                    for provider, stats in provider_summary.items():
                        if provider in self.session_stats["pdf"]["provider_stats"]:
                            self.session_stats["pdf"]["provider_stats"][provider][
                                "processed"
                            ] += stats.get("success", 0)
                            self.session_stats["pdf"]["provider_stats"][provider][
                                "failed"
                            ] += stats.get("failed", 0)
                            self.session_stats["pdf"]["provider_stats"][provider][
                                "mismatches"
                            ] += stats.get("mismatches", 0)

                    if files_processed > 0 or files_failed > 0:
                        cycle_duration = (
                            datetime.now() - cycle_start_time
                        ).total_seconds()
                        logger.info(
                            f" PDF Cycle completed in {cycle_duration:.2f}s - {files_processed} processed, {files_failed} failed"
                        )

                # Wait for next polling interval (with early exit if stop requested)
                if not self._stop_event.wait(self.pdf_polling_interval):
                    continue
                else:
                    logger.info("Stop event received, exiting PDF scheduler loop")
                    break

            except Exception as e:
                logger.error(f"Error in PDF scheduler cycle: {str(e)}")
                if not self._stop_event.wait(10):
                    continue
                else:
                    break

        logger.info("PDF processing cycle ended")

    def _run_call_cycle(self):
        """
        Call processing cycle (new logic for your service)
        """
        logger.info("Call processing cycle started")

        with self.app.app_context():  # ✅ Add this line
            while self.is_running and not self._stop_event.is_set():
                try:
                    cycle_start_time = datetime.now()
                    logger.debug(f"Starting call processing cycle")

                    try:
                        self.call_processing_service.process_call_recordings()

                        call_stats = (
                            self.call_processing_service.get_processing_statistics()
                        )
                        self.session_stats["call_processing"][
                            "processing_stats"
                        ] = call_stats

                        if call_stats.get("total_runs", 0) > 0:
                            cycle_duration = (
                                datetime.now() - cycle_start_time
                            ).total_seconds()
                            logger.info(
                                f" Call Processing Cycle completed in {cycle_duration:.2f}s"
                            )
                            logger.info(
                                f"   Total runs: {call_stats.get('total_runs', 0)}"
                            )
                            logger.info(
                                f"   Successful: {call_stats.get('successful_runs', 0)}"
                            )
                            logger.info(
                                f"   Failed: {call_stats.get('failed_runs', 0)}"
                            )

                    except Exception as e:
                        logger.error(f"Error in call processing: {str(e)}")
                        self.session_stats["call_processing"]["processing_stats"][
                            "failed_runs"
                        ] += 1

                    if not self._stop_event.wait(self.call_polling_interval):
                        continue
                    else:
                        logger.info("Stop event received, exiting call processing loop")
                        break

                except Exception as e:
                    logger.error(f"Error in call processing cycle: {str(e)}")
                    if not self._stop_event.wait(10):
                        continue
                    else:
                        break

        logger.info("Call processing cycle ended")

    def _test_pdf_combinations(self):
        """Test PDF API connections for all enabled input type and provider combinations"""
        try:
            return self.pdf_processing_service.test_provider_connections()
        except Exception as e:
            logger.error(f"PDF Provider API testing failed: {str(e)}")
            return [
                {
                    "input_type": input_type,
                    "provider": provider,
                    "success": False,
                    "message": f"PDF Service initialization failed: {str(e)}",
                }
                for input_type in self.enabled_input_types
                for provider in self.enabled_providers
            ]

    def _test_call_processing(self):
        """Test Call processing service availability"""
        try:
            result = {
                "service": "call_processing",
                "success": True,
                "message": "Call processing service initialized successfully",
                "api_keys": {
                    "deepgram_available": bool(
                        self.call_processing_service.deepgram_api_key
                    ),
                    "gemini_available": bool(
                        self.call_processing_service.gemini_api_key
                    ),
                },
            }

            # Check if API keys are available
            if not self.call_processing_service.deepgram_api_key:
                result["success"] = False
                result["message"] = "Deepgram API key not found"
            elif not self.call_processing_service.gemini_api_key:
                result["success"] = False
                result["message"] = "Gemini API key not found"

            return [result]

        except Exception as e:
            logger.error(f"Call processing service test failed: {str(e)}")
            return [
                {
                    "service": "call_processing",
                    "success": False,
                    "message": f"Call processing service test failed: {str(e)}",
                }
            ]

    def process_manual_pdf_batch(self):
        """Manually trigger a single PDF batch processing cycle"""
        try:
            logger.info("=== Manual PDF Batch Processing Triggered ===")
            if self.app:
                with self.app.app_context():
                    result = self.pdf_processing_service.process_batch()
            else:
                result = self.pdf_processing_service.process_batch()
            return result
        except Exception as e:
            logger.error(f"Manual PDF batch processing error: {str(e)}")
            return {
                "success": False,
                "error": f"Manual PDF batch processing failed: {str(e)}",
            }

    def process_manual_call_batch(self):
        """Manually trigger call processing"""
        try:
            logger.info("=== Manual Call Processing Triggered ===")
            self.call_processing_service.process_call_recordings()

            # Get updated statistics
            call_stats = self.call_processing_service.get_processing_statistics()

            return {
                "success": True,
                "message": "Manual call processing completed",
                "statistics": call_stats,
            }
        except Exception as e:
            logger.error(f"Manual call processing error: {str(e)}")
            return {
                "success": False,
                "error": f"Manual call processing failed: {str(e)}",
            }

    def process_manual_batch(self):
        """Process both PDF and Call batches manually"""
        try:
            pdf_result = self.process_manual_pdf_batch()
            call_result = self.process_manual_call_batch()

            return {
                "success": True,
                "message": "Manual processing completed for both services",
                "pdf_result": pdf_result,
                "call_result": call_result,
            }
        except Exception as e:
            logger.error(f"Manual batch processing error: {str(e)}")
            return {
                "success": False,
                "error": f"Manual batch processing failed: {str(e)}",
            }

    # Delegation methods to processing service
    def get_batch_details(self, batch_id):
        """Get detailed information about a specific batch"""
        try:
            if self.app:
                with self.app.app_context():
                    result = self.pdf_processing_service.get_batch_details(batch_id)
            else:
                result = self.pdf_processing_service.get_batch_details(batch_id)
            return result
        except Exception as e:
            logger.error(f"Error getting batch details: {str(e)}")
            return {"success": False, "error": f"Failed to pause scheduler: {str(e)}"}

    def resume_scheduler(self):
        """Resume the scheduler after pausing"""
        try:
            if self.is_running:
                return {
                    "success": False,
                    "message": "Scheduler is already running",
                    "status": "already_running",
                }
            return self.start()
        except Exception as e:
            logger.error(f"Error resuming scheduler: {str(e)}")
            return {"success": False, "error": f"Failed to resume scheduler: {str(e)}"}

    def pause_scheduler(self):
        """Pause the scheduler temporarily"""
        try:
            if not self.is_running:
                return {
                    "success": False,
                    "message": "Scheduler is not running",
                    "status": "not_running",
                }
            return self.stop()
        except Exception as e:
            logger.error(f"Error pausing scheduler: {str(e)}")
            return {"success": False, "error": f"Failed to pause scheduler: {str(e)}"}

    def get_current_batch_status(self):
        """Get the status of the currently processing batch"""
        try:
            current_batch_id = self.session_stats.get("current_batch_id")
            if not current_batch_id:
                return {"success": True, "message": "No current batch", "data": None}
            return self.get_batch_details(current_batch_id)
        except Exception as e:
            logger.error(f"Error getting current batch status: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get current batch status: {str(e)}",
            }

    def get_configuration_summary(self):
        """Get current scheduler configuration summary"""
        try:
            return {
                "success": True,
                "data": {
                    "scheduler_config": {
                        "polling_interval": self.pdf_polling_interval,
                        "enabled": self.pdf_enabled,
                        "mismatch_handling": self.mismatch_handling,
                    },
                    "processing_config": {
                        "enabled_providers": self.enabled_providers,
                        "enabled_input_types": self.enabled_input_types,
                        "total_combinations": len(self.enabled_providers)
                        * len(self.enabled_input_types),
                    },
                    "service_architecture": True,
                    "processing_service_config": self.pdf_processing_service.dao.get_configuration_summary(),
                },
            }
        except Exception as e:
            logger.error(f"Error getting configuration summary: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get configuration summary: {str(e)}",
            }

    def get_recent_batches(self, limit=10):
        """Get recent batch information"""
        try:
            if self.app:
                with self.app.app_context():
                    result = self.pdf_processing_service.get_recent_batches(limit)
            else:
                result = self.pdf_processing_service.get_recent_batches(limit)
            return result
        except Exception as e:
            logger.error(f"Error getting recent batches: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get recent batches: {str(e)}",
            }

    def cleanup_old_batches(self, days_old=30):
        """Clean up old batch files"""
        try:
            if self.app:
                with self.app.app_context():
                    result = self.pdf_processing_service.cleanup_old_batches(days_old)
            else:
                result = self.pdf_processing_service.cleanup_old_batches(days_old)
            return result
        except Exception as e:
            logger.error(f"Error during batch cleanup: {str(e)}")
            return {"success": False, "error": f"Batch cleanup failed: {str(e)}"}

    def get_enhanced_provider_status(self, provider=None, input_type=None):
        """
        Get enhanced status for specific provider/input type or all combinations

        Args:
            provider (str, optional): Specific provider to get status for
            input_type (str, optional): Specific input type to get status for

        Returns:
            dict: Enhanced provider/input type specific status information
        """
        try:
            if provider and provider not in self.enabled_providers:
                return {
                    "success": False,
                    "error": f"Provider {provider} is not enabled",
                }

            if input_type and input_type not in self.enabled_input_types:
                return {
                    "success": False,
                    "error": f"Input type {input_type} is not enabled",
                }

            # Get enhanced database stats
            if self.app:
                with self.app.app_context():
                    db_stats = self.pdf_processing_service.get_statistics()
            else:
                db_stats = self.pdf_processing_service.get_statistics()

            if provider and input_type:
                # Return status for specific combination
                combination_key = f"{input_type}_{provider}"
                combination_session_stats = self.session_stats["combination_stats"].get(
                    combination_key, {}
                )
                combination_db_stats = (
                    db_stats.get("by_combination", {})
                    .get(input_type, {})
                    .get(provider, {})
                )

                return {
                    "success": True,
                    "combination": f"{input_type}/{provider}",
                    "data": {
                        "session_stats": combination_session_stats,
                        "database_stats": combination_db_stats,
                        "enabled": True,
                        "service_architecture": True,
                    },
                }
            elif provider:
                # Return status for specific provider across all input types
                provider_db_stats = db_stats.get("by_provider", {}).get(provider, {})
                provider_session_stats = self.session_stats["provider_stats"].get(
                    provider, {}
                )

                return {
                    "success": True,
                    "provider": provider,
                    "data": {
                        "session_stats": provider_session_stats,
                        "database_stats": provider_db_stats,
                        "enabled": provider in self.enabled_providers,
                        "input_types": {
                            input_type: self.session_stats["combination_stats"].get(
                                f"{input_type}_{provider}", {}
                            )
                            for input_type in self.enabled_input_types
                        },
                        "service_architecture": True,
                    },
                }
            elif input_type:
                # Return status for specific input type across all providers
                input_type_db_stats = db_stats.get("by_input_type", {}).get(
                    input_type, {}
                )
                input_type_session_stats = self.session_stats["input_type_stats"].get(
                    input_type, {}
                )

                return {
                    "success": True,
                    "input_type": input_type,
                    "data": {
                        "session_stats": input_type_session_stats,
                        "database_stats": input_type_db_stats,
                        "enabled": input_type in self.enabled_input_types,
                        "providers": {
                            provider: self.session_stats["combination_stats"].get(
                                f"{input_type}_{provider}", {}
                            )
                            for provider in self.enabled_providers
                        },
                        "service_architecture": True,
                    },
                }
            else:
                # Return status for all combinations
                return {
                    "success": True,
                    "data": {
                        "enabled_providers": self.enabled_providers,
                        "enabled_input_types": self.enabled_input_types,
                        "session_stats": {
                            "provider_stats": self.session_stats["provider_stats"],
                            "input_type_stats": self.session_stats["input_type_stats"],
                            "combination_stats": self.session_stats[
                                "combination_stats"
                            ],
                        },
                        "database_stats": db_stats,
                        "overall_stats": {
                            "total_batches_processed": self.session_stats[
                                "total_batches_processed"
                            ],
                            "total_processed": self.session_stats[
                                "total_files_processed"
                            ],
                            "total_failed": self.session_stats["total_files_failed"],
                            "total_mismatches": self.session_stats[
                                "total_provider_mismatches"
                            ],
                            "current_batch_id": self.session_stats["current_batch_id"],
                        },
                        "config": {
                            "mismatch_handling": self.mismatch_handling,
                            "polling_interval": self.pdf_polling_interval,
                            "service_architecture": True,
                        },
                        "recent_batches": db_stats.get("recent_batches", []),
                    },
                }

        except Exception as e:
            logger.error(f"Error getting enhanced status: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get enhanced status: {str(e)}",
            }

    def _count_available_pdf_files(self):
        """Count available PDF files across all enabled providers and input types"""
        total_files = 0
        try:
            # Use the folder structure from PDF processing service
            folders = self.pdf_processing_service.folders
            for input_type in self.enabled_input_types:
                for provider in self.enabled_providers:
                    try:
                        input_folder = folders["INPUT"][input_type.upper()][provider.upper()]
                        if os.path.exists(input_folder):
                            pdf_files = [f for f in os.listdir(input_folder) if f.lower().endswith('.pdf')]
                            total_files += len(pdf_files)
                    except Exception as e:
                        logger.warning(f"Error counting files for {input_type}/{provider}: {str(e)}")
        except Exception as e:
            logger.warning(f"Error accessing PDF folders: {str(e)}")
        return total_files

    def _count_available_call_files(self):
        """Count available call recording files"""
        try:
            # Use the folder paths from call processor service
            input_folder = self.call_processing_service.folder_paths.get("input_folder", "")
            if os.path.exists(input_folder):
                # Count audio files (common audio extensions)
                audio_files = [f for f in os.listdir(input_folder) 
                              if f.lower().endswith(('.wav', '.mp3', '.m4a', '.flac', '.aac', '.ogg'))]
                return len(audio_files)
            return 0
        except Exception as e:
            logger.warning(f"Error counting call files: {str(e)}")
            return 0

    def process_unified_batch(self):
        """Process both PDF and call recording files as a single unified batch"""
        
        try:
            logger.info("=== Starting Unified Batch Processing ===")
            
            # Count available files
            pdf_file_count = self._count_available_pdf_files()
            call_file_count = self._count_available_call_files()
            total_file_count = pdf_file_count + call_file_count
            
            logger.info(f"Found {pdf_file_count} PDF files and {call_file_count} call files (total: {total_file_count})")
            
            # Skip if no files to process
            if total_file_count == 0:
                logger.info("No files available for processing")
                return {
                    "success": True,
                    "message": "No files available for processing",
                    "pdf_files": 0,
                    "call_files": 0,
                    "total_files": 0
                }
            
            # Create single batch_run_log entry using PDFProcessingDAO
            if self.app:
                with self.app.app_context():
                    # Using the existing PDF processing DAO method
                    batch_config_id = 1  # Default batch config ID
                    batch_run_id = self.pdf_processing_service.dao.create_batch_run_log(batch_config_id)
            else:
                batch_config_id = 1  # Default batch config ID
                batch_run_id = self.pdf_processing_service.dao.create_batch_run_log(batch_config_id)
            
            logger.info(f"Created unified batch_run_log entry with ID: {batch_run_id}")
            
            # Create unified batch folder structure
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            unified_batch_name = f"batch_{timestamp}"
            unified_batch_path = os.path.join(
                self.pdf_processing_service.folders["OUTPUT"], 
                unified_batch_name
            )
            os.makedirs(unified_batch_path, exist_ok=True)
            logger.info(f"Created unified batch folder: {unified_batch_path}")
            
            # Update batch_run_log with folder name
            if self.app:
                with self.app.app_context():
                    self.pdf_processing_service.dao.update_batch_run_log_folder(batch_run_id, unified_batch_name)
            else:
                self.pdf_processing_service.dao.update_batch_run_log_folder(batch_run_id, unified_batch_name)
            
            # Process PDF files (if any)
            pdf_results = {"files_processed": 0, "files_failed": 0}
            if pdf_file_count > 0:
                logger.info("Processing PDF files...")
                if self.app:
                    with self.app.app_context():
                        pdf_result = self.pdf_processing_service.process_batch(batch_run_id, unified_batch_path)
                else:
                    pdf_result = self.pdf_processing_service.process_batch(batch_run_id, unified_batch_path)
                
                if pdf_result.get("success"):
                    pdf_results["files_processed"] = pdf_result.get("files_processed", 0)
                    pdf_results["files_failed"] = pdf_result.get("files_failed", 0)
            
            # Process call recording files (if any)  
            call_results = {"files_processed": 0, "files_failed": 0}
            if call_file_count > 0:
                logger.info("Processing call recording files...")
                # Create call_recording folder inside the unified batch folder
                call_recording_folder = os.path.join(unified_batch_path, "call_recording")
                os.makedirs(call_recording_folder, exist_ok=True)
                
                if self.app:
                    with self.app.app_context():
                        call_result = self.call_processing_service.process_call_recordings(batch_run_id, call_recording_folder)
                else:
                    call_result = self.call_processing_service.process_call_recordings(batch_run_id, call_recording_folder)
                
                # Get actual results from call processing
                if call_result:
                    call_results["files_processed"] = call_result.get("files_processed", call_file_count)
                    call_results["files_failed"] = call_result.get("files_failed", 0)
                else:
                    call_results["files_processed"] = call_file_count  # Assume all processed successfully
            
            # Calculate totals
            total_processed = pdf_results["files_processed"] + call_results["files_processed"]
            total_failed = pdf_results["files_failed"] + call_results["files_failed"]
            
            # Update batch_run_log with final results using PDFProcessingDAO
            if self.app:
                with self.app.app_context():
                    self.pdf_processing_service.dao.complete_batch_run_log(
                        batch_run_id, 
                        "COMPLETED", 
                        total_processed, 
                        total_failed
                    )
            else:
                self.pdf_processing_service.dao.complete_batch_run_log(
                    batch_run_id, 
                    "COMPLETED", 
                    total_processed, 
                    total_failed
                )
            
            logger.info(f"Unified batch processing completed: {total_processed} processed, {total_failed} failed")
            
            return {
                "success": True,
                "message": "Unified batch processing completed",
                "batch_run_id": batch_run_id,
                "batch_folder": unified_batch_path,
                "batch_name": unified_batch_name,
                "pdf_results": pdf_results,
                "call_results": call_results,
                "totals": {
                    "files_processed": total_processed,
                    "files_failed": total_failed,
                    "total_files": total_file_count
                }
            }
            
        except Exception as e:
            logger.error(f"Error in unified batch processing: {str(e)}")
            return {
                "success": False,
                "error": f"Unified batch processing failed: {str(e)}"
            }

    def start_unified_scheduler(self):
        """Start unified scheduler that processes both PDF and call recordings in single batches"""
        try:
            activity_log_service.log_user_activity(
                    user_id=1,
                    user_name='System',
                    action="PDF Scheduler started",
                    status="SUCCESS",
                    activity_type_id=59,  # SCH001 - PDF Scheduler started
                    comments=f"Scheduler started with status: running"
                )
            if self.is_running:
                return {
                    "success": False,
                    "message": "Unified scheduler is already running",
                    "status": "already_running",
                }

            logger.info("=== Starting Unified Scheduler (Single Batch Mode) ===")
            
            # Test services
            pdf_api_test_results = self._test_pdf_combinations()
            call_api_test_results = self._test_call_processing()
            
            # Reset session statistics
            self.session_stats = {
                "started_at": datetime.now(),
                "cycles_completed": 0,
                "unified_batches_processed": 0,
                "pdf": {
                    "total_batches_processed": 0,
                    "total_files_processed": 0,
                    "total_files_failed": 0,
                    "total_provider_mismatches": 0,
                    "current_batch_id": None,
                    "last_batch_summary": None,
                },
                "call_processing": {
                    "total_batches_processed": 0,
                    "total_files_processed": 0,
                    "total_files_failed": 0,
                    "current_batch_id": None,
                    "last_batch_summary": None,
                },
            }

            # Start unified processing thread
            self.is_running = True
            self._stop_event.clear()
            
            # Use shorter polling interval for unified processing
            unified_polling_interval = min(self.pdf_polling_interval, self.call_polling_interval)
            
            self.unified_thread = threading.Thread(
                target=self._run_unified_cycle,
                args=(unified_polling_interval,),
                daemon=True
            )
            self.unified_thread.start()
            logger.info("Unified processing thread started")

            return {
                "success": True,
                "message": "Unified scheduler started successfully",
                "status": "running",
                "polling_interval": unified_polling_interval,
                "pdf_api_test_results": pdf_api_test_results,
                "call_api_test_results": call_api_test_results,
                "mode": "unified_single_batch"
            }

        except Exception as e:
            logger.error(f"Error starting unified scheduler: {str(e)}")
            self.is_running = False
            return {
                "success": False,
                "message": f"Failed to start unified scheduler: {str(e)}",
                "status": "error",
            }

    def _run_unified_cycle(self, polling_interval):
        """Run unified processing cycle that creates single batch_run_log entries"""
        logger.info("Unified processing cycle started")
        
        while self.is_running and not self._stop_event.is_set():
            try:
                cycle_start_time = datetime.now()
                logger.debug("Starting unified processing cycle")
                
                # Process unified batch
                if self.app:
                    with self.app.app_context():
                        batch_result = self.process_unified_batch()
                else:
                    batch_result = self.process_unified_batch()
                
                # Update session statistics
                if batch_result.get("success"):
                    if batch_result.get("batch_run_id"):
                        self.session_stats["unified_batches_processed"] += 1
                        
                        # Update PDF stats
                        pdf_results = batch_result.get("pdf_results", {})
                        self.session_stats["pdf"]["total_files_processed"] += pdf_results.get("files_processed", 0)
                        self.session_stats["pdf"]["total_files_failed"] += pdf_results.get("files_failed", 0)
                        
                        # Update call processing stats
                        call_results = batch_result.get("call_results", {})
                        self.session_stats["call_processing"]["total_files_processed"] += call_results.get("files_processed", 0)
                        self.session_stats["call_processing"]["total_files_failed"] += call_results.get("files_failed", 0)
                    
                    totals = batch_result.get("totals", {})
                    total_processed = totals.get("files_processed", 0)
                    total_failed = totals.get("files_failed", 0)
                    
                    if total_processed > 0 or total_failed > 0:
                        cycle_duration = (datetime.now() - cycle_start_time).total_seconds()
                        logger.info(
                            f"Unified cycle completed in {cycle_duration:.2f}s - "
                            f"{total_processed} processed, {total_failed} failed"
                        )
                
                self.session_stats["cycles_completed"] += 1
                
                # Wait for next polling interval
                if not self._stop_event.wait(polling_interval):
                    continue
                else:
                    logger.info("Stop event received, exiting unified scheduler loop")
                    break
                    
            except Exception as e:
                logger.error(f"Error in unified scheduler cycle: {str(e)}")
                if not self._stop_event.wait(10):
                    continue
                else:
                    break
        
        logger.info("Unified processing cycle ended")

    def pause_scheduler(self):
        """Pause the scheduler temporarily"""
        try:
            if not self.is_running:
                return {
                    "success": False,
                    "message": "Scheduler is not running",
                    "status": "not_running",
                }
            return self.stop()
        except Exception as e:
            logger.error(f"Error pausing scheduler: {str(e)}")
            return {"success": False, "error": f"Failed to pause scheduler: {str(e)}"}