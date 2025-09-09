import os
import shutil
import json
from datetime import datetime
from config.config_loader import load_config
from dao.pdf_processing_dao import PDFProcessingDAO
from services.gemini_ai_service import GeminiAIService
import logging
from models import db  # ADD THIS IMPORT - it was missing
from models.batch_log import BatchLog  # ADD THIS IMPORT

logger = logging.getLogger(__name__)


class PDFProcessingService:
    """PDF Processing Service with proper business logic separation"""

    def __init__(self):
        """Initialize service with DAO and AI service dependencies"""
        logger.info("Initializing PDFProcessingService with proper architecture")
        self.config = load_config()

        # Initialize dependencies
        self.dao = PDFProcessingDAO()
        self.gemini_service = GeminiAIService()

        # Get configuration
        self.folders = self.config["FOLDERS"]["PDF_PROCESSING"]
        self.enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]
        self.enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
        self.mismatch_handling = self.config["PDF_PROCESSING"]["MISMATCH_HANDLING"]

        # Ensure folder structure exists
        self._ensure_folder_structure()

        logger.info(
            f"PDFProcessingService initialized for input types: {self.enabled_input_types}"
        )
        logger.info(f"Enabled providers: {self.enabled_providers}")

    def process_batch(self, provided_batch_run_id=None, provided_batch_folder=None):
        """Process complete batch with proper service orchestration

        Args:
            provided_batch_run_id: Optional batch_run_id from unified scheduler
            provided_batch_folder: Optional batch folder from unified scheduler
        """
        batch_run_id = None
        batch_config_id = None

        try:
            logger.info("=== Starting Batch Processing with Service Architecture ===")

            # Step 1: Get or create batch configuration and run log
            if provided_batch_run_id:
                batch_run_id = provided_batch_run_id
                logger.info(f"Using provided batch_run_id: {batch_run_id}")
            else:
                batch_config_id = self.dao.get_or_create_batch_config()
                batch_run_id = self.dao.create_batch_run_log(batch_config_id)
                logger.info(f"Created new batch_run_id: {batch_run_id}")

            # Step 2: Move all files from input to processing folders
            moved_files_by_type_and_provider = self._move_all_files_to_processing()
            total_files = self._count_total_files(moved_files_by_type_and_provider)

            if total_files == 0:
                self.dao.complete_batch_run_log(batch_run_id, "COMPLETED", 0, 0)
                return {
                    "success": True,
                    "message": "No files to process",
                    "batch_run_id": batch_run_id,
                    "batch_folder": None,
                    "total_files": 0,
                    "provider_summary": {},
                    "input_type_summary": {},
                }

            # Step 3: Create or use batch folder structure
            if provided_batch_folder:
                # Use provided folder structure from unified scheduler
                batch_folder = {
                    "batch_folder": provided_batch_folder,
                    "batch_name": os.path.basename(provided_batch_folder),
                    "folder_structure": self._create_folder_structure_in_existing_batch(
                        provided_batch_folder
                    ),
                }
                logger.info(f"Using provided batch folder: {provided_batch_folder}")
            else:
                # Create new batch folder structure
                batch_folder = self._create_batch_folder()
                self.dao.update_batch_run_log_folder(
                    batch_run_id, batch_folder["batch_name"]
                )
                logger.info(f"Created new batch folder: {batch_folder['batch_name']}")

            # Step 4: Process files by input type and provider
            processing_results = self._process_all_files(
                moved_files_by_type_and_provider, batch_folder, batch_run_id
            )

            # Step 5: Create and save comprehensive summary
            batch_summary = self._create_batch_summary(
                processing_results, total_files, batch_folder
            )
            self._save_batch_summary(batch_folder, batch_summary)

            # Step 6: Complete batch run
            total_success = batch_summary["overall_summary"]["total_success"]
            total_failed = batch_summary["overall_summary"]["total_failed"]
            self.dao.complete_batch_run_log(
                batch_run_id, "COMPLETED", total_success, total_failed
            )

            logger.info(
                f"=== Batch Completed: {total_success} success, {total_failed} failed ==="
            )

            return {
                "success": True,
                "message": "Batch processing completed successfully",
                "batch_run_id": batch_run_id,
                "batch_folder": batch_folder["batch_name"],
                "total_files": total_files,
                "files_processed": total_success,
                "files_failed": total_failed,
                "provider_summary": batch_summary["provider_summary"],
                "input_type_summary": batch_summary["input_type_summary"],
                "success_rate": batch_summary["overall_summary"]["success_rate"],
            }

        except Exception as e:
            logger.error(f"Batch processing error: {str(e)}")
            if batch_run_id:
                self.dao.complete_batch_run_log(batch_run_id, "FAILED", 0, 0, str(e))

            return {
                "success": False,
                "error": f"Batch processing failed: {str(e)}",
                "batch_run_id": batch_run_id,
                "total_files": 0,
                "files_processed": 0,
                "files_failed": 0,
            }

    def _move_all_files_to_processing(self):
        """Move files from all input folders to processing folders"""
        moved_files = {}

        for input_type in self.enabled_input_types:
            moved_files[input_type] = {}

            for provider in self.enabled_providers:
                try:
                    input_folder = self.folders["INPUT"][input_type.upper()][
                        provider.upper()
                    ]
                    processing_folder = self.folders["PROCESSING"][input_type.upper()][
                        provider.upper()
                    ]

                    moved_file_paths = self._move_provider_files(
                        input_folder, processing_folder
                    )
                    moved_files[input_type][provider] = moved_file_paths

                    if moved_file_paths:
                        logger.info(
                            f"Moved {len(moved_file_paths)} {input_type} files for {provider}"
                        )

                except Exception as e:
                    logger.error(
                        f"Error moving {input_type}/{provider} files: {str(e)}"
                    )
                    moved_files[input_type][provider] = []

        return moved_files

    def _move_provider_files(self, input_folder, processing_folder):
        """Move files from input to processing folder"""
        try:
            if not os.path.exists(input_folder):
                return []

            moved_files = []
            for filename in os.listdir(input_folder):
                if filename.lower().endswith(".pdf"):
                    input_path = os.path.join(input_folder, filename)
                    processing_path = os.path.join(processing_folder, filename)

                    # Handle duplicate filenames
                    counter = 1
                    base_name, ext = os.path.splitext(filename)
                    while os.path.exists(processing_path):
                        new_filename = f"{base_name}_{counter}{ext}"
                        processing_path = os.path.join(processing_folder, new_filename)
                        counter += 1

                    shutil.move(input_path, processing_path)
                    moved_files.append(processing_path)

            return moved_files

        except Exception as e:
            logger.error(f"Error moving files from {input_folder}: {str(e)}")
            return []

    def _count_total_files(self, moved_files_by_type_and_provider):
        """Count total files across all input types and providers"""
        total = 0
        for input_type_files in moved_files_by_type_and_provider.values():
            for provider_files in input_type_files.values():
                total += len(provider_files)
        return total

    def _create_batch_folder(self):
        """Create batch folder with input type and provider organization"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        batch_name = f"batch_{timestamp}"
        batch_path = os.path.join(self.folders["OUTPUT"], batch_name)

        # Create main batch folder
        os.makedirs(batch_path, exist_ok=True)

        # Create input_type/provider folder structure
        folder_structure = {}
        for input_type in self.enabled_input_types:
            folder_structure[input_type] = {}

            for provider in self.enabled_providers:
                provider_folder = os.path.join(batch_path, input_type, provider)
                os.makedirs(provider_folder, exist_ok=True)

                # Create subfolders
                folder_structure[input_type][provider] = {
                    "main": provider_folder,
                    "succeeded_files": os.path.join(provider_folder, "succeeded_files"),
                    "failed_files": os.path.join(provider_folder, "failed_files"),
                    "raw_responses": os.path.join(provider_folder, "raw_responses"),
                    "parsed_responses": os.path.join(
                        provider_folder, "parsed_responses"
                    ),
                    "mismatches": os.path.join(provider_folder, "mismatches"),
                    "errors": os.path.join(provider_folder, "errors"),
                }

                # Create all subfolders
                for subfolder_path in folder_structure[input_type][provider].values():
                    if subfolder_path != folder_structure[input_type][provider]["main"]:
                        os.makedirs(subfolder_path, exist_ok=True)

        return {
            "batch_folder": batch_path,
            "batch_name": batch_name,
            "folder_structure": folder_structure,
        }

    def _create_folder_structure_in_existing_batch(self, existing_batch_path):
        """Create PDF/Fax folder structure within an existing batch folder"""
        folder_structure = {}

        for input_type in self.enabled_input_types:
            folder_structure[input_type] = {}

            for provider in self.enabled_providers:
                provider_folder = os.path.join(
                    existing_batch_path, input_type, provider
                )
                os.makedirs(provider_folder, exist_ok=True)

                # Create subfolders
                folder_structure[input_type][provider] = {
                    "main": provider_folder,
                    "succeeded_files": os.path.join(provider_folder, "succeeded_files"),
                    "failed_files": os.path.join(provider_folder, "failed_files"),
                    "errors": os.path.join(provider_folder, "errors"),
                    "raw_responses": os.path.join(provider_folder, "raw_responses"),
                    "parsed_responses": os.path.join(
                        provider_folder, "parsed_responses"
                    ),
                    "mismatches": os.path.join(provider_folder, "mismatches"),
                }

                # Create all subfolders
                for subfolder_path in folder_structure[input_type][provider].values():
                    if subfolder_path != folder_structure[input_type][provider]["main"]:
                        os.makedirs(subfolder_path, exist_ok=True)

        return folder_structure

    def _process_all_files(
        self, moved_files_by_type_and_provider, batch_folder, batch_run_id
    ):
        """Process all files organized by input type and provider"""
        processing_results = {}

        for input_type, providers_files in moved_files_by_type_and_provider.items():
            processing_results[input_type] = {}

            for provider, file_paths in providers_files.items():
                if not file_paths:
                    continue

                logger.info(
                    f"Processing {len(file_paths)} {input_type} files for {provider}"
                )

                result = self._process_provider_files(
                    input_type, provider, file_paths, batch_folder, batch_run_id
                )
                processing_results[input_type][provider] = result

                logger.info(
                    f"  {input_type}/{provider}: {result['success_count']} success, "
                    f"{result['failed_count']} failed"
                )

        return processing_results

    def _process_provider_files(
        self, input_type, provider, file_paths, batch_folder, batch_run_id
    ):
        """Process files for a specific input type and provider combination"""
        results = []
        success_count = 0
        failed_count = 0
        mismatches = []
        confidence_scores = []

        for file_path in file_paths:
            filename = os.path.basename(file_path)

            try:
                result = self._process_single_file(
                    file_path, input_type, provider, batch_folder, batch_run_id
                )
                results.append(result)

                if result["success"]:
                    success_count += 1
                    confidence_score = result.get("confidence_score", 0.0)
                    if isinstance(confidence_score, str):
                        try:
                            confidence_score = float(confidence_score)
                        except (ValueError, TypeError):
                            confidence_score = 0.0
                    confidence_scores.append(confidence_score)

                    # Check for provider mismatch
                    if result.get("provider_mismatch", False):
                        mismatches.append(
                            {
                                "filename": filename,
                                "input_type": input_type,
                                "folder_provider": provider,
                                "detected_provider": result.get("detected_provider"),
                                "action_taken": result.get("mismatch_info", {}).get(
                                    "action", "processed_with_warning"
                                ),
                                "batch_log_entry_id": result.get(
                                    "batch_log_entry_id"
                                ),  # Include for tracking
                            }
                        )
                else:
                    failed_count += 1

                    # Check if failure was due to mismatch requiring manual review
                    if result.get("requires_manual_review", False):
                        mismatches.append(
                            {
                                "filename": filename,
                                "input_type": input_type,
                                "folder_provider": provider,
                                "detected_provider": result.get("detected_provider"),
                                "action_taken": "flagged_for_manual_review",
                                "batch_log_entry_id": result.get(
                                    "batch_log_entry_id"
                                ),  # Include for tracking
                            }
                        )

            except Exception as file_error:
                logger.error(
                    f"Critical error processing {input_type}/{provider} file {filename}: {str(file_error)}"
                )
                failed_count += 1

                # Create batch log entry for critical error
                try:
                    provider_id = self.dao.get_provider_id_by_name(provider)
                    batch_log_entry_id = self.dao.create_batch_log_entry(
                        batch_run_id,
                        filename,
                        "FAILED",
                        f"Critical error: {str(file_error)}",
                        provider_id,
                        input_type,
                    )

                    results.append(
                        {
                            "filename": filename,
                            "success": False,
                            "error": f"Critical error: {str(file_error)}",
                            "input_type": input_type,
                            "provider": provider,
                            "batch_log_entry_id": batch_log_entry_id,
                        }
                    )
                except Exception as log_error:
                    logger.error(f"Failed to create batch log entry: {str(log_error)}")
                    results.append(
                        {
                            "filename": filename,
                            "success": False,
                            "error": f"Critical error: {str(file_error)}",
                            "input_type": input_type,
                            "provider": provider,
                            "batch_log_entry_id": None,
                        }
                    )

        avg_confidence = (
            round(sum(confidence_scores) / len(confidence_scores), 3)
            if confidence_scores
            else 0.0
        )

        return {
            "success_count": success_count,
            "failed_count": failed_count,
            "mismatches": mismatches,
            "results": results,
            "summary": {
                "files_processed": len(file_paths),
                "success": success_count,
                "failed": failed_count,
                "provider_mismatches": len(mismatches),
                "avg_confidence": avg_confidence,
            },
        }

    # def _process_single_file(self, file_path, input_type, provider, batch_folder, batch_run_id):
    #     """Process a single file with complete workflow and dual storage"""
    #     filename = os.path.basename(file_path)
    #     file_upload_id = None
    #     batch_log_entry_id = None

    #     try:
    #         # Step 1: Validate file
    #         if not self._validate_file(file_path):
    #             error_msg = f"File validation failed: {filename}"
    #             self._save_error_report(batch_folder, input_type, provider, filename, error_msg)
    #             final_path = self._move_to_failed_folder(file_path, batch_folder, input_type, provider)

    #             provider_id = self.dao.get_provider_id_by_name(provider)
    #             batch_log_entry_id = self.dao.create_batch_log_entry(
    #                 batch_run_id, filename, 'FAILED', error_msg, provider_id, input_type
    #             )

    #             return {
    #                 'filename': filename,
    #                 'success': False,
    #                 'error': error_msg,
    #                 'input_type': input_type,
    #                 'provider': provider,
    #                 'batch_log_entry_id': batch_log_entry_id
    #             }

    #         # Step 2: Create database record
    #         file_upload_id = self.dao.create_file_record(file_path, input_type, provider, batch_folder)

    #         # Step 3: Process with Gemini AI
    #         gemini_result = self.gemini_service.extract_provider_data(file_path, provider, input_type)

    #         # Step 4: Save raw response
    #         self._save_raw_response(batch_folder, input_type, provider, filename, gemini_result.get('raw_response', ''))

    #         if gemini_result['success']:
    #             # Step 5: Save parsed response
    #             self._save_parsed_response(batch_folder, input_type, provider, filename, gemini_result)

    #             # Step 6: Create SUCCESS batch log entry and get its ID
    #             provider_id = self.dao.get_provider_id_by_name(provider)
    #             batch_log_entry_id = self.dao.create_batch_log_entry(
    #                 batch_run_id, filename, 'SUCCESS', None, provider_id, input_type
    #             )

    #             # Step 7: Store extracted data with batch_log_entry_id (DUAL STORAGE)
    #             # records_created = self.dao.store_extracted_data(
    #             #     file_upload_id, provider, input_type, gemini_result, batch_log_entry_id
    #             # )
    #             records_created = self.dao._store_provider_data_in_database(
    #                 file_upload_id, provider, input_type, gemini_result, batch_log_entry_id
    #             )

    #             # Step 8: Move to succeeded folder and update database
    #             final_path = self._move_to_succeeded_folder(file_path, batch_folder, input_type, provider)
    #             self.dao.update_file_location_and_status(file_upload_id, final_path, 'succeeded', input_type, provider)

    #             return {
    #                 'filename': filename,
    #                 'success': True,
    #                 'input_type': input_type,
    #                 'provider': provider,
    #                 'detected_provider': gemini_result.get('detected_provider'),
    #                 'provider_match': gemini_result.get('provider_match', True),
    #                 'provider_mismatch': gemini_result.get('provider_mismatch', False),
    #                 'confidence_score': gemini_result.get('confidence_score'),
    #                 'document_type': gemini_result.get('document_type'),
    #                 'records_created': records_created,
    #                 'file_upload_id': file_upload_id,
    #                 'batch_log_entry_id': batch_log_entry_id,
    #                 'final_path': final_path,
    #                 'mismatch_info': gemini_result.get('mismatch_info')
    #             }
    #         else:
    #             # Step 5: Handle processing failure
    #             error_msg = gemini_result.get('error', 'Unknown processing error')

    #             # Create FAILED batch log entry and get its ID
    #             provider_id = self.dao.get_provider_id_by_name(provider)
    #             batch_log_entry_id = self.dao.create_batch_log_entry(
    #                 batch_run_id, filename, 'FAILED', error_msg, provider_id, input_type
    #             )

    #             # Check if it's a mismatch requiring special handling
    #             if gemini_result.get('requires_manual_review', False):
    #                 self._save_mismatch_report(batch_folder, input_type, provider, filename, gemini_result)
    #                 final_path = self._move_to_failed_folder(file_path, batch_folder, input_type, provider)
    #                 status = 'manual_review'
    #             else:
    #                 self._save_error_report(batch_folder, input_type, provider, filename, error_msg)
    #                 final_path = self._move_to_failed_folder(file_path, batch_folder, input_type, provider)
    #                 status = 'failed'

    #             self.dao.update_file_location_and_status(file_upload_id, final_path, status, input_type, provider)

    #             # If there's partial extracted data even in failure, try to store it
    #             if gemini_result.get('extracted_data'):
    #                 try:
    #                     self.dao.store_extracted_data(
    #                         file_upload_id, provider, input_type, gemini_result, batch_log_entry_id
    #                     )
    #                 except Exception as store_error:
    #                     logger.warning(f"Failed to store partial extracted data: {str(store_error)}")

    #             return {
    #                 'filename': filename,
    #                 'success': False,
    #                 'error': error_msg,
    #                 'input_type': input_type,
    #                 'provider': provider,
    #                 'detected_provider': gemini_result.get('detected_provider'),
    #                 'requires_manual_review': gemini_result.get('requires_manual_review', False),
    #                 'requires_auto_correction': gemini_result.get('requires_auto_correction', False),
    #                 'file_upload_id': file_upload_id,
    #                 'batch_log_entry_id': batch_log_entry_id,
    #                 'final_path': final_path,
    #                 'mismatch_info': gemini_result.get('mismatch_info')
    #             }

    #     except Exception as e:
    #         error_msg = f"Processing exception: {str(e)}"
    #         logger.error(f"Error processing {input_type}/{provider} file {filename}: {error_msg}")

    #         # Save error report and cleanup
    #         try:
    #             self._save_error_report(batch_folder, input_type, provider, filename, error_msg)
    #             if file_upload_id:
    #                 final_path = self._move_to_failed_folder(file_path, batch_folder, input_type, provider)
    #                 self.dao.update_file_location_and_status(file_upload_id, final_path, 'failed', input_type, provider)

    #             # Create FAILED batch log entry for exception
    #             provider_id = self.dao.get_provider_id_by_name(provider)
    #             batch_log_entry_id = self.dao.create_batch_log_entry(
    #                 batch_run_id, filename, 'FAILED', error_msg, provider_id, input_type
    #             )
    #         except Exception as cleanup_error:
    #             logger.error(f"Error during cleanup: {str(cleanup_error)}")

    #         return {
    #             'filename': filename,
    #             'success': False,
    #             'error': error_msg,
    #             'input_type': input_type,
    #             'provider': provider,
    #             'file_upload_id': file_upload_id,
    #             'batch_log_entry_id': batch_log_entry_id
    #         }

    def _process_single_file(
        self, file_path, input_type, provider, batch_folder, batch_run_id
    ):
        """Process a single file with complete workflow - ENHANCED to store data even on failures"""
        filename = os.path.basename(file_path)
        file_upload_id = None
        batch_log_entry_id = None

        try:
            # Step 1: Validate file
            if not self._validate_file(file_path):
                error_msg = f"File validation failed: {filename}"
                self._save_error_report(
                    batch_folder, input_type, provider, filename, error_msg
                )
                final_path = self._move_to_failed_folder(
                    file_path, batch_folder, input_type, provider
                )

                provider_id = self.dao.get_provider_id_by_name(provider)
                batch_log_entry_id = self.dao.create_batch_log_entry(
                    batch_run_id, filename, "FAILED", error_msg, provider_id, input_type
                )

                return {
                    "filename": filename,
                    "success": False,
                    "error": error_msg,
                    "input_type": input_type,
                    "provider": provider,
                    "batch_log_entry_id": batch_log_entry_id,
                }

            # Step 2: Create database record
            file_upload_id = self.dao.create_file_record(
                file_path, input_type, provider, batch_folder
            )

            # Step 3: Process with Gemini AI
            gemini_result = self.gemini_service.extract_provider_data(
                file_path, provider, input_type
            )

            # Step 4: Save raw response (ALWAYS save this, even on failure)
            self._save_raw_response(
                batch_folder,
                input_type,
                provider,
                filename,
                gemini_result.get("raw_response", ""),
            )

            # Step 5: Create batch log entry REGARDLESS of success/failure
            provider_id = self.dao.get_provider_id_by_name(provider)

            if gemini_result["success"]:
                # SUCCESS CASE
                batch_log_entry_id = self.dao.create_batch_log_entry(
                    batch_run_id, filename, "SUCCESS", None, provider_id, input_type
                )
                logger.info(
                    f"SUCCESS: Created batch_log entry with ID: {batch_log_entry_id} for {filename}"
                )

                # Save parsed response
                self._save_parsed_response(
                    batch_folder, input_type, provider, filename, gemini_result
                )

                # Store extracted data (dual storage)
                try:
                    records_created_extracted = self.dao.store_extracted_data(
                        file_upload_id,
                        provider,
                        input_type,
                        gemini_result,
                        batch_log_entry_id,
                    )
                    logger.info(
                        f"SUCCESS: Stored {records_created_extracted} records in extracted_data table"
                    )
                    logger.info(f"Using file name1:::{filename}")
                    logger.info(f"Using path name2:::{file_path}")
                    records_updated_verification = (
                        self.dao._store_provider_data_in_database(
                            file_upload_id,
                            provider,
                            input_type,
                            gemini_result,
                            batch_log_entry_id,
                            filename,
                        )
                    )
                    logger.info(
                        f"SUCCESS: Updated {records_updated_verification} records in eligibility_verification_values table"
                    )

                except Exception as storage_error:
                    logger.error(
                        f"ERROR: STORAGE ERROR for {filename}: {str(storage_error)}"
                    )
                    # Update batch_log status but don't return failure yet
                    try:
                        batch_log = (
                            db.session.query(BatchLog)
                            .filter_by(id=batch_log_entry_id)
                            .first()
                        )
                        if batch_log:
                            batch_log.status = "STORAGE_FAILED"
                            batch_log.error = (
                                f"Storage failed: {str(storage_error)[:450]}"
                            )
                            db.session.commit()
                    except Exception as update_error:
                        logger.error(
                            f"Failed to update batch_log status: {str(update_error)}"
                        )

                # Move to succeeded folder
                final_path = self._move_to_succeeded_folder(
                    file_path, batch_folder, input_type, provider
                )
                self.dao.update_file_location_and_status(
                    file_upload_id, final_path, "succeeded", input_type, provider
                )

                return {
                    "filename": filename,
                    "success": True,
                    "input_type": input_type,
                    "provider": provider,
                    "detected_provider": gemini_result.get("detected_provider"),
                    "provider_match": gemini_result.get("provider_match", True),
                    "confidence_score": gemini_result.get("confidence_score"),
                    "batch_log_entry_id": batch_log_entry_id,
                    "final_path": final_path,
                }

            else:
                # FAILURE CASE - BUT STILL STORE METADATA
                error_msg = gemini_result.get("error", "Unknown processing error")

                batch_log_entry_id = self.dao.create_batch_log_entry(
                    batch_run_id, filename, "FAILED", error_msg, provider_id, input_type
                )
                logger.info(
                    f"FAILED: Created batch_log entry with ID: {batch_log_entry_id} for {filename}"
                )

                # NEW: Store failure metadata in extracted_data table
                try:
                    failure_metadata = {
                        "success": False,
                        "error": error_msg,
                        "provider": provider,
                        "input_type": input_type,
                        "raw_response": gemini_result.get("raw_response", ""),
                        "confidence_score": 0.0,
                        "processing_failed": True,
                    }

                    records_created = self.dao.store_extracted_data(
                        file_upload_id,
                        provider,
                        input_type,
                        failure_metadata,
                        batch_log_entry_id,
                    )
                    logger.info(
                        f"FAILURE: Stored {records_created} failure metadata records in extracted_data table"
                    )

                except Exception as failure_storage_error:
                    logger.error(
                        f"ERROR: Could not store failure metadata: {str(failure_storage_error)}"
                    )

                # Try to store partial data if any exists
                if gemini_result.get("extracted_data") or gemini_result.get(
                    "partial_data"
                ):
                    try:
                        logger.info(
                            f"PARTIAL: Attempting to store partial extracted data for {filename}"
                        )
                        partial_records = self.dao.store_extracted_data(
                            file_upload_id,
                            provider,
                            input_type,
                            gemini_result,
                            batch_log_entry_id,
                        )
                        logger.info(
                            f"PARTIAL: Stored {partial_records} partial data records"
                        )
                    except Exception as partial_error:
                        logger.warning(
                            f"Could not store partial data: {str(partial_error)}"
                        )

                # Save error report and move to failed folder
                self._save_error_report(
                    batch_folder, input_type, provider, filename, error_msg
                )
                final_path = self._move_to_failed_folder(
                    file_path, batch_folder, input_type, provider
                )
                self.dao.update_file_location_and_status(
                    file_upload_id, final_path, "failed", input_type, provider
                )

                return {
                    "filename": filename,
                    "success": False,
                    "error": error_msg,
                    "input_type": input_type,
                    "provider": provider,
                    "batch_log_entry_id": batch_log_entry_id,
                    "final_path": final_path,
                    "metadata_stored": True,  # Indicate that failure metadata was stored
                }

        except Exception as e:
            error_msg = f"Processing exception: {str(e)}"
            logger.error(
                f"ERROR: Error processing {input_type}/{provider} file {filename}: {error_msg}"
            )

            # Even in exceptions, try to store basic error info
            try:
                if file_upload_id:
                    provider_id = self.dao.get_provider_id_by_name(provider)
                    batch_log_entry_id = self.dao.create_batch_log_entry(
                        batch_run_id,
                        filename,
                        "EXCEPTION",
                        error_msg[:450],
                        provider_id,
                        input_type,
                    )

                    # Store exception metadata
                    exception_metadata = {
                        "success": False,
                        "error": error_msg,
                        "provider": provider,
                        "input_type": input_type,
                        "exception": True,
                        "confidence_score": 0.0,
                    }

                    records_created = self.dao.store_extracted_data(
                        file_upload_id,
                        provider,
                        input_type,
                        exception_metadata,
                        batch_log_entry_id,
                    )
                    logger.info(
                        f"EXCEPTION: Stored {records_created} exception metadata records"
                    )

            except Exception as cleanup_error:
                logger.error(
                    f"ERROR: Error during exception cleanup: {str(cleanup_error)}"
                )

            return {
                "filename": filename,
                "success": False,
                "error": error_msg,
                "input_type": input_type,
                "provider": provider,
                "batch_log_entry_id": batch_log_entry_id,
            }

    def _validate_file(self, file_path):
        """Validate file before processing"""
        try:
            if not os.path.exists(file_path):
                return False

            file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
            max_size = self.config["PDF_PROCESSING"]["FILE_VALIDATION"][
                "MAX_FILE_SIZE_MB"
            ]
            min_size = (
                self.config["PDF_PROCESSING"]["FILE_VALIDATION"]["MIN_FILE_SIZE_KB"]
                / 1024
            )

            return min_size <= file_size_mb <= max_size

        except Exception:
            return False

    def _move_to_succeeded_folder(self, file_path, batch_folder, input_type, provider):
        """Move file to succeeded folder"""
        destination_folder = batch_folder["folder_structure"][input_type][provider][
            "succeeded_files"
        ]
        return self._move_file_to_folder(file_path, destination_folder)

    def _move_to_failed_folder(self, file_path, batch_folder, input_type, provider):
        """Move file to failed folder"""
        destination_folder = batch_folder["folder_structure"][input_type][provider][
            "failed_files"
        ]
        return self._move_file_to_folder(file_path, destination_folder)

    def _move_file_to_folder(self, file_path, destination_folder):
        """Generic file move with duplicate handling"""
        try:
            filename = os.path.basename(file_path)
            dest_path = os.path.join(destination_folder, filename)

            # Handle duplicates
            counter = 1
            base_name, ext = os.path.splitext(filename)
            while os.path.exists(dest_path):
                new_filename = f"{base_name}_{counter}{ext}"
                dest_path = os.path.join(destination_folder, new_filename)
                counter += 1

            shutil.move(file_path, dest_path)

            # Return relative path for database storage
            output_folder = self.folders["OUTPUT"]
            relative_path = os.path.relpath(dest_path, output_folder)
            return relative_path

        except Exception as e:
            logger.error(f"File move failed: {str(e)}")
            return file_path

    def _save_raw_response(
        self, batch_folder, input_type, provider, filename, raw_response
    ):
        """Save raw response in provider-specific folder"""
        try:
            base_name = os.path.splitext(filename)[0]
            raw_filename = f"{base_name}_raw_response.txt"
            raw_path = os.path.join(
                batch_folder["folder_structure"][input_type][provider]["raw_responses"],
                raw_filename,
            )

            with open(raw_path, "w", encoding="utf-8") as f:
                f.write(raw_response or "No raw response available")

        except Exception as e:
            logger.error(
                f"Raw response save failed for {input_type}/{provider}: {str(e)}"
            )

    def _save_parsed_response(
        self, batch_folder, input_type, provider, filename, gemini_results
    ):
        """Save parsed response in provider-specific folder"""
        try:
            base_name = os.path.splitext(filename)[0]
            json_filename = f"{base_name}_parsed_response.json"
            json_path = os.path.join(
                batch_folder["folder_structure"][input_type][provider][
                    "parsed_responses"
                ],
                json_filename,
            )

            parsed_data = {
                "processing_info": {
                    "filename": filename,
                    "input_type": input_type,
                    "provider": provider,
                    "processed_at": datetime.now().isoformat(),
                    "service_architecture": True,
                },
                "results": {
                    "success": gemini_results.get("success", False),
                    "provider_match": gemini_results.get("provider_match", True),
                    "detected_provider": gemini_results.get("detected_provider"),
                    "confidence_score": gemini_results.get("confidence_score"),
                    "document_type": gemini_results.get("document_type"),
                    "extracted_data": gemini_results.get("extracted_data", {}),
                    "provider_verification": gemini_results.get(
                        "provider_verification", {}
                    ),
                },
            }

            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(parsed_data, f, indent=2, default=str)

        except Exception as e:
            logger.error(
                f"Parsed response save failed for {input_type}/{provider}: {str(e)}"
            )

    def _save_error_report(
        self, batch_folder, input_type, provider, filename, error_message
    ):
        """Save error report in provider-specific folder"""
        try:
            base_name = os.path.splitext(filename)[0]
            error_filename = f"{base_name}_error_report.json"
            error_path = os.path.join(
                batch_folder["folder_structure"][input_type][provider]["errors"],
                error_filename,
            )

            error_data = {
                "file_info": {
                    "filename": filename,
                    "input_type": input_type,
                    "provider": provider,
                    "error_occurred_at": datetime.now().isoformat(),
                    "service_architecture": True,
                },
                "error_info": {
                    "error_message": error_message,
                    "error_type": "processing_error",
                },
            }

            with open(error_path, "w", encoding="utf-8") as f:
                json.dump(error_data, f, indent=2)

        except Exception as e:
            logger.error(
                f"Error report save failed for {input_type}/{provider}: {str(e)}"
            )

    def _save_mismatch_report(
        self, batch_folder, input_type, provider, filename, gemini_results
    ):
        """Save mismatch report in provider-specific folder"""
        try:
            base_name = os.path.splitext(filename)[0]
            mismatch_filename = f"{base_name}_mismatch_report.json"
            mismatch_path = os.path.join(
                batch_folder["folder_structure"][input_type][provider]["mismatches"],
                mismatch_filename,
            )

            mismatch_data = {
                "file_info": {
                    "filename": filename,
                    "input_type": input_type,
                    "expected_provider": provider,
                    "detected_provider": gemini_results.get("detected_provider"),
                    "mismatch_occurred_at": datetime.now().isoformat(),
                    "service_architecture": True,
                },
                "mismatch_info": gemini_results.get("mismatch_info", {}),
                "provider_verification": gemini_results.get(
                    "provider_verification", {}
                ),
                "action_required": gemini_results.get("requires_manual_review", False),
            }

            with open(mismatch_path, "w", encoding="utf-8") as f:
                json.dump(mismatch_data, f, indent=2)

        except Exception as e:
            logger.error(
                f"Mismatch report save failed for {input_type}/{provider}: {str(e)}"
            )

    def _create_batch_summary(self, processing_results, total_files, batch_folder):
        """Create comprehensive batch summary"""
        # Calculate overall totals
        total_success = 0
        total_failed = 0
        all_mismatches = []

        # Organize summaries
        provider_summary = {}
        input_type_summary = {}

        for input_type, providers_results in processing_results.items():
            input_type_summary[input_type] = {
                "total_files": 0,
                "success": 0,
                "failed": 0,
                "mismatches": 0,
                "providers": {},
            }

            for provider, result in providers_results.items():
                # Update totals
                total_success += result["success_count"]
                total_failed += result["failed_count"]
                all_mismatches.extend(result["mismatches"])

                # Provider summary
                if provider not in provider_summary:
                    provider_summary[provider] = {
                        "total_files": 0,
                        "success": 0,
                        "failed": 0,
                        "mismatches": 0,
                        "input_types": {},
                    }

                provider_summary[provider]["total_files"] += result["summary"][
                    "files_processed"
                ]
                provider_summary[provider]["success"] += result["success_count"]
                provider_summary[provider]["failed"] += result["failed_count"]
                provider_summary[provider]["mismatches"] += len(result["mismatches"])
                provider_summary[provider]["input_types"][input_type] = result[
                    "summary"
                ]

                # Input type summary
                input_type_summary[input_type]["total_files"] += result["summary"][
                    "files_processed"
                ]
                input_type_summary[input_type]["success"] += result["success_count"]
                input_type_summary[input_type]["failed"] += result["failed_count"]
                input_type_summary[input_type]["mismatches"] += len(
                    result["mismatches"]
                )
                input_type_summary[input_type]["providers"][provider] = result[
                    "summary"
                ]

        return {
            "batch_info": {
                "batch_started_at": datetime.now().isoformat(),
                "total_files": total_files,
                "input_types_processed": list(processing_results.keys()),
                "providers_processed": self.enabled_providers,
                "service_architecture": True,
            },
            "provider_summary": provider_summary,
            "input_type_summary": input_type_summary,
            "overall_summary": {
                "total_success": total_success,
                "total_failed": total_failed,
                "total_mismatches": len(all_mismatches),
                "success_rate": (
                    round((total_success / total_files * 100), 2)
                    if total_files > 0
                    else 0.0
                ),
            },
            "mismatch_details": all_mismatches,
            "file_organization": {
                "structure": "output/batch_*/input_type/provider/category/",
                "succeeded_files_location": "succeeded_files/",
                "failed_files_location": "failed_files/",
                "responses_location": "raw_responses|parsed_responses/",
                "errors_location": "errors/",
            },
        }

    def _save_batch_summary(self, batch_folder, batch_summary):
        """Save batch summary to file"""
        try:
            summary_path = os.path.join(
                batch_folder["batch_folder"], "batch_summary.json"
            )

            with open(summary_path, "w", encoding="utf-8") as f:
                json.dump(batch_summary, f, indent=2, default=str)

        except Exception as e:
            logger.error(f"Batch summary save failed: {str(e)}")

    def _ensure_folder_structure(self):
        """Create folder structure for input types and providers"""
        try:
            # Create input and processing folders for each input type and provider
            for input_type in self.enabled_input_types:
                for provider in self.enabled_providers:
                    input_type_key = input_type.upper()
                    provider_key = provider.upper()

                    # Input folders
                    input_folder = self.folders["INPUT"][input_type_key][provider_key]
                    os.makedirs(input_folder, exist_ok=True)

                    # Processing folders
                    processing_folder = self.folders["PROCESSING"][input_type_key][
                        provider_key
                    ]
                    os.makedirs(processing_folder, exist_ok=True)

            # Create unified output folder
            os.makedirs(self.folders["OUTPUT"], exist_ok=True)

            logger.info(
                "Folder structure created successfully for all input types and providers"
            )

        except Exception as e:
            logger.error(f"Error creating folder structure: {str(e)}")
            raise

    # Statistics and monitoring methods
    def get_statistics(self):
        """Get processing statistics"""
        try:
            return self.dao.get_enhanced_stats()
        except Exception as e:
            logger.error(f"Error getting statistics: {str(e)}")
            return {
                "error": str(e),
                "overall": {
                    "total_files": 0,
                    "succeeded_files": 0,
                    "failed_files": 0,
                    "success_rate": 0.0,
                },
                "by_provider": {},
                "by_input_type": {},
                "recent_batches": [],
            }

    def get_batch_details(self, batch_id):
        """Get detailed information about a specific batch"""
        try:
            return self.dao.get_batch_details(batch_id)
        except Exception as e:
            logger.error(f"Error getting batch details: {str(e)}")
            return {"success": False, "error": f"Failed to get batch details: {str(e)}"}

    def get_recent_batches(self, limit=10):
        """Get recent batch information"""
        try:
            return self.dao.get_recent_batches(limit)
        except Exception as e:
            logger.error(f"Error getting recent batches: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get recent batches: {str(e)}",
            }

    def cleanup_old_batches(self, days_old=30):
        """Clean up old batch folders"""
        try:
            return self.dao.cleanup_old_batches(days_old)
        except Exception as e:
            logger.error(f"Error during batch cleanup: {str(e)}")
            return {"success": False, "error": f"Batch cleanup failed: {str(e)}"}

    def test_provider_connections(self):
        """Test API connections for all enabled providers and input types"""
        test_results = []

        try:
            for input_type in self.enabled_input_types:
                for provider in self.enabled_providers:
                    logger.info(f"Testing {input_type}/{provider} connection...")

                    try:
                        result = self.gemini_service.test_provider_api_connection(
                            provider, input_type
                        )
                        test_results.append(
                            {
                                "input_type": input_type,
                                "provider": provider,
                                "success": result["success"],
                                "message": result.get(
                                    "message", result.get("error", "Unknown")
                                ),
                            }
                        )

                        if result["success"]:
                            logger.info(
                                f" {input_type}/{provider} API connection successful"
                            )
                        else:
                            logger.error(
                                f" {input_type}/{provider} API connection failed: {result.get('error')}"
                            )

                    except Exception as provider_error:
                        logger.error(
                            f" {input_type}/{provider} API test exception: {str(provider_error)}"
                        )
                        test_results.append(
                            {
                                "input_type": input_type,
                                "provider": provider,
                                "success": False,
                                "message": f"Test exception: {str(provider_error)}",
                            }
                        )

            return test_results

        except Exception as e:
            logger.error(f" Provider API testing failed: {str(e)}")
            return [
                {
                    "input_type": input_type,
                    "provider": provider,
                    "success": False,
                    "message": f"Service initialization failed: {str(e)}",
                }
                for input_type in self.enabled_input_types
                for provider in self.enabled_providers
            ]
