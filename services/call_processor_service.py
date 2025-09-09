import os
import logging
import json
import re
import requests
from typing import Dict, List, Optional
from datetime import datetime, timezone
from config.config_loader import load_config
from dao.call_processor_dao import CallProcessorDAO
import time
from services.gemini_ai_service import GeminiAIService
import sys

# Configure stdout encoding to handle Unicode characters
sys.stdout.reconfigure(encoding="utf-8")

logger = logging.getLogger(__name__)


class CallProcessorService:
    def __init__(self):
        # Use the existing config_loader from your application
        self.config = load_config()
        self.processing_stats = {
            "total_runs": 0,
            "successful_runs": 0,
            "failed_runs": 0,
            "last_run_time": None,
            "last_run_duration": 0,
            "fastest_run": float("inf"),
            "slowest_run": 0,
            "total_processing_time": 0,
        }

        # Get folder paths from config - specific to call recording processing
        base_input_folder = self.config["FOLDERS"]["PDF_PROCESSING"]["INPUT_FOLDER"]
        self.folder_paths = {
            "input_folder": os.path.join(base_input_folder, "call_recording"),
            "output_folder": self.config["FOLDERS"]["PDF_PROCESSING"]["OUTPUT"],
            "processed_folder": self.config["FOLDERS"]["PDF_PROCESSING"]["PROCESSED"],
            "processing_folder": self.config["FOLDERS"]["PDF_PROCESSING"][
                "PROCESSING_FOLDER"
            ],
            "error_folder": self.config["FOLDERS"]["PDF_PROCESSING"]["ERROR"],
            "backup_folder": self.config["FOLDERS"]["PDF_PROCESSING"]["BACKUP"],
        }

        if not self.folder_paths:
            logger.error(
                "Folder paths not found in config file. Please check your config. (config_tct.yaml)"
            )
            raise ValueError("Folder paths not found in config file.")

        logger.info(f"Using folder paths from config file: {self.folder_paths}")

        # Initialize DAOs - Updated for ORM
        self.gemini_service = GeminiAIService()
        self.call_processor_dao = CallProcessorDAO()
        self.scheduler = None
        self._create_folders()
        self.deepgram_api_key = self.config["API"]["DEEPGRAM_API"]
        self.gemini_api_key = self.config["API"]["GEMINI_API"]

        if not self.deepgram_api_key or not self.gemini_api_key:
            logger.warning(
                "API keys not found in config file. Please check your config_tct.yaml file."
            )

    def _format_duration(self, seconds: float) -> str:
        """Format duration in a human-readable format"""
        if seconds < 60:
            return f"{seconds:.2f} seconds"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            remaining_seconds = seconds % 60
            return f"{minutes}m {remaining_seconds:.2f}s"
        else:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            remaining_seconds = seconds % 60
            return f"{hours}h {minutes}m {remaining_seconds:.2f}s"

    def _update_processing_stats(self, duration: float, success: bool):
        """Update processing statistics"""
        self.processing_stats["total_runs"] += 1
        self.processing_stats["last_run_time"] = datetime.now()
        self.processing_stats["last_run_duration"] = duration
        self.processing_stats["total_processing_time"] += duration

        if success:
            self.processing_stats["successful_runs"] += 1
        else:
            self.processing_stats["failed_runs"] += 1

        if duration < self.processing_stats["fastest_run"]:
            self.processing_stats["fastest_run"] = duration

        if duration > self.processing_stats["slowest_run"]:
            self.processing_stats["slowest_run"] = duration

    def get_processing_statistics(self) -> dict:
        """Get processing statistics"""
        stats = self.processing_stats.copy()
        if stats["total_runs"] > 0:
            stats["average_processing_time"] = (
                stats["total_processing_time"] / stats["total_runs"]
            )
            stats["average_processing_time_formatted"] = self._format_duration(
                stats["average_processing_time"]
            )

        stats["last_run_duration_formatted"] = self._format_duration(
            stats["last_run_duration"]
        )
        stats["fastest_run_formatted"] = (
            self._format_duration(stats["fastest_run"])
            if stats["fastest_run"] != float("inf")
            else "N/A"
        )
        stats["slowest_run_formatted"] = self._format_duration(stats["slowest_run"])

        return stats

    def _create_folders(self) -> None:
        """Create necessary folders if they don't exist"""
        for folder in self.folder_paths.values():
            os.makedirs(folder, exist_ok=True)
            logger.info(f"Ensured folder exists: {folder}")
        
        # Create call recording specific subfolders
        call_recording_folders = [
            os.path.join(self.folder_paths["processing_folder"], "call_recording"),
            os.path.join(self.folder_paths["processed_folder"], "call_recording"), 
            os.path.join(self.folder_paths["error_folder"], "call_recording")
        ]
        
        for folder in call_recording_folders:
            os.makedirs(folder, exist_ok=True)
            logger.info(f"Ensured call recording subfolder exists: {folder}")

    def schedule_processing(self, interval_minutes: int = 2) -> bool:
        """Schedule processing to run at specified intervals"""
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.interval import IntervalTrigger

            if self.scheduler is None:
                self.scheduler = BackgroundScheduler()

            # Remove existing job if it exists
            if self.scheduler.get_job("process_calls"):
                self.scheduler.remove_job("process_calls")

            # Add new job
            self.scheduler.add_job(
                func=self.process_call_recordings,
                trigger=IntervalTrigger(minutes=interval_minutes),
                id="process_calls",
                name="Process Call Recordings",
                replace_existing=True,
            )

            if not self.scheduler.running:
                self.scheduler.start()

            logger.info(f"Scheduled call processing every {interval_minutes} minutes")
            return True

        except Exception as e:
            logger.error(f"Error scheduling processing: {str(e)}")
            return False

    def stop_scheduling(self) -> bool:
        """Stop the scheduled processing"""
        try:
            if self.scheduler and self.scheduler.running:
                self.scheduler.shutdown()
                logger.info("Stopped scheduled processing")
                return True
            return False
        except Exception as e:
            logger.error(f"Error stopping scheduler: {str(e)}")
            return False

    def _transcribe_with_deepgram(self, audio_path: str) -> str:
        """Transcribe audio using Deepgram API"""
        logger.info(f"Transcribing audio: {audio_path}")

        url = "https://api.deepgram.com/v1/listen"
        params = {
            "model": "nova-2",
            "smart_format": "true",
            "diarize": "true",
            "punctuate": "true",
            "language": "en-US",
        }

        with open(audio_path, "rb") as f:
            audio_data = f.read()

        headers = {
            "Authorization": f"Token {self.deepgram_api_key}",
            "Content-Type": "audio/mp3",
        }

        response = requests.post(url, params=params, headers=headers, data=audio_data)

        if response.status_code == 200:
            result = response.json()
            transcript = result["results"]["channels"][0]["alternatives"][0][
                "transcript"
            ]
            return transcript
        else:
            error_msg = f"Deepgram API error: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return f"Error: {response.status_code} - {response.text}"

    def _analyze_with_gemini(
        self, transcript_text: str, base_name: str, output_folder: str = None
    ) -> Dict:
        """Analyze transcript using existing GeminiAIService"""
        logger.info(f"Analyzing transcript with Gemini: {base_name}")

        try:
            # Use your existing GeminiAIService instead of direct API calls
            analysis_result = self.gemini_service.analyze_call_transcript(
                transcript_text, base_name, output_folder
            )

            # The existing service returns a different format, so we adapt it
            if analysis_result.get("success") or analysis_result.get("json"):
                return {
                    "text": analysis_result.get("text", ""),
                    "json": analysis_result.get("json"),
                }
            else:
                error_msg = analysis_result.get(
                    "error", "Unknown error from Gemini service"
                )

                logger.error(f"Gemini analysis failed: {error_msg}")
                return {"text": error_msg, "json": None}

        except Exception as e:
            error_msg = f"Error calling Gemini service for {base_name}: {str(e)}"
            logger.error(error_msg)
            return {"text": error_msg, "json": None}

    def _extract_and_fix_json(self, text: str) -> Optional[Dict]:
        """
        Extract and fix JSON from text output

        Args:
            text: Text containing JSON

        Returns:
            Parsed JSON dictionary or None if parsing fails
        """
        # First, try to find JSON pattern in the text
        json_match = re.search(r"({[\s\S]*})", text)
        if not json_match:
            return None

        json_text = json_match.group(1).strip()

        # Try parsing as is
        try:
            return json.loads(json_text)
        except json.JSONDecodeError:
            # If that fails, try various fixing methods

            # 1. Basic fixes
            try:
                # Replace single quotes with double quotes
                fixed = json_text.replace("'", '"')
                # Fix trailing commas
                fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
                return json.loads(fixed)
            except json.JSONDecodeError:
                pass

            # 2. More aggressive fixes
            try:
                # Fix unquoted keys
                fixed = re.sub(
                    r"([{,]\s*)([a-zA-Z0-9_]+)(\s*:)", r'\1"\2"\3', json_text
                )
                # Replace single quotes with double quotes
                fixed = fixed.replace("'", '"')
                # Fix trailing commas
                fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
                return json.loads(fixed)
            except json.JSONDecodeError:
                pass

            # 3. Last resort: Try to build a basic structure
            try:
                # Build JSON manually from key elements in the text
                logger.info("Attempting to build JSON manually from structured text...")

                structured_json = {"patients": [], "practice": {}, "callDetails": {}}

                # Extract patient name
                name_match = re.search(
                    r"(?:patient name|full name|patient\'s name)[:\s]*([A-Za-z\s\.]+)",
                    text,
                    re.IGNORECASE,
                )
                if name_match:
                    patient = {"fullName": name_match.group(1).strip()}

                    # Extract DOB if present
                    dob_match = re.search(
                        r"(?:date of birth|dob|born on)[:\s]*(\d{1,2}\/\d{1,2}\/\d{4})",
                        text,
                        re.IGNORECASE,
                    )
                    if dob_match:
                        patient["dateOfBirth"] = dob_match.group(1).strip()

                    # Add basic insurance info
                    patient["insurance"] = {}

                    # Extract insurance company if present
                    company_match = re.search(
                        r"(?:insurance company|carrier)[:\s]*([A-Za-z\s]+)",
                        text,
                        re.IGNORECASE,
                    )
                    if company_match:
                        patient["insurance"]["company"] = company_match.group(1).strip()

                    # Add the patient to the list
                    structured_json["patients"].append(patient)

                return structured_json
            except Exception as e:
                logger.error(f"Manual JSON building failed: {e}")
                return None

    def _create_or_get_batch_log(self, filename: str, batch_id: str) -> int:
        """
        Create batch_log record with proper foreign key relationship - Fixed for ORM
        """
        try:
            # First create a batch_run_log entry for call recordings
            from models.batch_run_log import BatchRunLog
            from models import db

            batch_run = BatchRunLog(
                batch_config_id=1,  # Default batch config for call recordings
                start_datetime=datetime.now(timezone.utc),
                status="PROCESSING",
                user_id=1,  # Default user ID
                reference_folder="call_recordings",
                total_rows=1,
                processed_rows=0,
                createdby=1,
                lastmodifiedby=1,
            )

            db.session.add(batch_run)
            db.session.flush()  # Get the batch_id
            batch_run_id = batch_run.batch_id

            logger.info(f"Created batch_run_log entry with batch_id: {batch_run_id}")

            # Now create batch_log entry with the valid batch_run_id
            batch_log_id = self.call_processor_dao.create_batch_log_entry(
                batch_log_id=batch_run_id,  # Use the actual batch_run_id as foreign key
                file_name=filename,
                status="PROCESSING",
                error=None,
                provider_id=11,  # Default to Delta Dental provider ID
                input_type="call_recording",
            )

            logger.info(
                f"Created batch_log record with ID: {batch_log_id}, batch_run_id: {batch_run_id}"
            )

            # Commit the transaction
            db.session.commit()
            return batch_log_id

        except Exception as e:
            logger.error(f"Error creating batch_log record: {str(e)}")
            db.session.rollback()
            return None

    def _store_file_info(
        self, filename: str, file_path: str, batch_id: str, batch_run_id: int = None
    ) -> tuple:
        """
        Store file information - Always create new record
        """
        import os

        relative_path = os.path.basename(file_path)

        # Use existing batch_run_id if provided, otherwise create new one
        if batch_run_id:
            # Create batch_log entry using existing batch_run_id
            batch_log_id = self.call_processor_dao.create_batch_log_entry(
                batch_log_id=batch_run_id,
                file_name=filename,
                status="PROCESSING",
                error=None,
                provider_id=11,
                input_type="call_recording",
            )
        else:
            # Fallback to old behavior (create new batch_run_log per file)
            batch_log_id = self._create_or_get_batch_log(filename, batch_id)

        logger.info(
            f"Storing file info with relative path: {relative_path}, batch_log_id: {batch_log_id}"
        )

        # Always create new fileupload record (each processing run gets its own record)
        file_data = {
            "uploadfilename": filename,
            "uploadfiletype": "mp3",
            "filerecordtype": "call_recording",
            "filelocation": relative_path,
            "iv_insplan": None,
            "practiceid": None,
            "createdby": None,
            # "status": "processed"
        }

        fileuploadid = self.call_processor_dao.insert_file_upload(file_data)
        logger.info(
            f"[SUCCESS] Created new fileuploadid: {fileuploadid} for {filename}"
        )
        return fileuploadid, batch_log_id

    def _store_extracted_data(
        self, fileuploadid: int, json_data: Dict, batch_log_id: int = None
    ) -> int:
        """
        Store extracted data - Prevent duplicates for same fileuploadid only
        """
        try:
            # Check if data already exists for THIS specific fileuploadid
            if self.call_processor_dao.check_if_file_already_processed(fileuploadid):
                logger.warning(
                    f"Extracted data already exists for fileuploadid {fileuploadid} - SKIPPING storage"
                )
                return 0

            logger.info(f"Storing new extracted data for fileuploadid: {fileuploadid}")

            extracted_data_list = []

            # 1. Store Patient Demographics
            if "patients" in json_data and len(json_data["patients"]) > 0:
                for i, patient in enumerate(json_data["patients"]):
                    patient_demographics = {
                        "fullName": patient.get("fullName"),
                        "dateOfBirth": patient.get("dateOfBirth"),
                        "memberId": patient.get("memberId"),
                        "groupNumber": patient.get("groupNumber"),
                        "groupName": patient.get("groupName"),
                    }

                    extracted_data_list.append(
                        {
                            "fileuploadid": fileuploadid,
                            "field_name": "patient_info",
                            "field_value": json.dumps(patient_demographics),
                            "confidence_score": 95.00,
                            "batch_log_id": batch_log_id,
                            "status": "processed",
                            "action_type": "extraction",
                        }
                    )

            # 2. Store Practice Information
            if "practice" in json_data:
                practice_data = json_data["practice"]
                extracted_data_list.append(
                    {
                        "fileuploadid": fileuploadid,
                        "field_name": "practice_info",
                        "field_value": json.dumps(practice_data),
                        "confidence_score": 90.00,
                        "batch_log_id": batch_log_id,
                        "status": "processed",
                        "action_type": "extraction",
                    }
                )

            # 3. Store Call Details
            if "callDetails" in json_data:
                call_data = json_data["callDetails"]
                extracted_data_list.append(
                    {
                        "fileuploadid": fileuploadid,
                        "field_name": "call_details",
                        "field_value": json.dumps(call_data),
                        "confidence_score": 85.00,
                        "batch_log_id": batch_log_id,
                        "status": "processed",
                        "action_type": "extraction",
                    }
                )

            # 4. Store Subscriber Info
            if "patients" in json_data and len(json_data["patients"]) > 0:
                for i, patient in enumerate(json_data["patients"]):
                    if "insurance" in patient:
                        insurance_data = patient["insurance"]

                        # Subscriber info
                        subscriber_info = {
                            "Insurance_company": insurance_data.get("company"),
                            "payorId": insurance_data.get("payorId"),
                            "claimAddress": insurance_data.get("claimAddress"),
                            "feeSchedule": insurance_data.get("feeSchedule"),
                        }

                        extracted_data_list.append(
                            {
                                "fileuploadid": fileuploadid,
                                "field_name": "subscriber_info",
                                "field_value": json.dumps(subscriber_info),
                                "confidence_score": 92.00,
                                "batch_log_id": batch_log_id,
                                "status": "processed",
                                "action_type": "extraction",
                            }
                        )

                        # Plan info
                        plan_info = {
                            "planType": insurance_data.get("planType"),
                            "Effective Date": insurance_data.get("effectiveDate"),
                            "terminationDate": insurance_data.get("terminationDate"),
                            "renewalType": insurance_data.get("renewalType"),
                            "Maximum$": insurance_data.get("annualMaximum"),
                            "Maximum Left: $": insurance_data.get(
                                "annualMaximumRemaining"
                            ),
                            "Maximum Used : $": insurance_data.get("annualMaximumUsed"),
                            "deductibleIndividual": insurance_data.get(
                                "deductibleIndividual"
                            ),
                            "Family Deductible:": insurance_data.get(
                                "deductibleFamily"
                            ),
                            "Deductible: $ MET & Not Met": insurance_data.get(
                                "deductibleMet"
                            ),
                            "deductibleRemaining": insurance_data.get(
                                "deductibleRemaining"
                            ),
                            "deductibleAppliesTo": insurance_data.get(
                                "deductibleAppliesTo", []
                            ),
                            "waitingPeriods": insurance_data.get("waitingPeriods", []),
                            "downgradeProvisions": insurance_data.get(
                                "downgradeProvisions", {}
                            ),
                        }

                        extracted_data_list.append(
                            {
                                "fileuploadid": fileuploadid,
                                "field_name": "plan_info",
                                "field_value": json.dumps(plan_info),
                                "confidence_score": 90.00,
                                "batch_log_id": batch_log_id,
                                "status": "processed",
                                "action_type": "extraction",
                            }
                        )

                        # Coverage info
                        coverage_info = {
                            "coveragePercentages": insurance_data.get(
                                "coveragePercentages", {}
                            )
                        }

                        extracted_data_list.append(
                            {
                                "fileuploadid": fileuploadid,
                                "field_name": "coverage_info",
                                "field_value": json.dumps(coverage_info),
                                "confidence_score": 88.00,
                                "batch_log_id": batch_log_id,
                                "status": "processed",
                                "action_type": "extraction",
                            }
                        )

            # 5. Store Procedure Codes
            if "patients" in json_data and len(json_data["patients"]) > 0:
                for i, patient in enumerate(json_data["patients"]):
                    if (
                        "procedureCodes" in patient
                        and len(patient["procedureCodes"]) > 0
                    ):
                        procedure_codes_data = patient["procedureCodes"]

                        extracted_data_list.append(
                            {
                                "fileuploadid": fileuploadid,
                                "field_name": "procedure_codes",
                                "field_value": json.dumps(procedure_codes_data),
                                "confidence_score": 93.00,
                                "batch_log_id": batch_log_id,
                                "status": "processed",
                                "action_type": "extraction",
                            }
                        )

            # 6. Store Additional Information
            if "additionalInformation" in json_data:
                additional_data = json_data["additionalInformation"]
                extracted_data_list.append(
                    {
                        "fileuploadid": fileuploadid,
                        "field_name": "additional_info",
                        "field_value": json.dumps(additional_data),
                        "confidence_score": 80.00,
                        "batch_log_id": batch_log_id,
                        "status": "processed",
                        "action_type": "extraction",
                    }
                )

            # 7. Store General Questions
            if "generalQuestions" in json_data:
                general_questions_data = json_data["generalQuestions"]
                extracted_data_list.append(
                    {
                        "fileuploadid": fileuploadid,
                        "field_name": "general_questions",
                        "field_value": json.dumps(general_questions_data),
                        "confidence_score": 85.00,
                        "batch_log_id": batch_log_id,
                        "status": "processed",
                        "action_type": "extraction",
                    }
                )

            logger.info(
                f"Prepared {len(extracted_data_list)} organized records for fileuploadid: {fileuploadid}"
            )

            # Insert all organized data
            if extracted_data_list:
                inserted_count = self.call_processor_dao.insert_extracted_data(
                    extracted_data_list
                )
                logger.info(
                    f"[SUCCESS] Stored {inserted_count} new extracted data records"
                )
                return inserted_count
            else:
                logger.warning(
                    f" No data extracted from JSON for fileuploadid: {fileuploadid}"
                )
                return 0

        except Exception as e:
            logger.error(
                f"Error storing JSON data for fileuploadid {fileuploadid}: {str(e)}"
            )
            raise

    def _update_batch_log_status(
        self, batch_log_id: int, status: str, error: str = None
    ):
        """Update batch_log record status - Updated for ORM"""
        try:
            if batch_log_id:
                update_data = {"id": batch_log_id, "status": status, "error": error}
                self.call_processor_dao.update_batch_log(update_data)
                logger.info(f"Updated batch_log {batch_log_id} status to {status}")
        except Exception as e:
            logger.error(f"Error updating batch_log status: {str(e)}")

    def process_call_recordings(self, batch_run_id=None, provided_batch_folder=None):
        """Main method - Always process files but prevent duplicate records with timing

        Args:
            batch_run_id: Optional batch_run_id from unified scheduler
            provided_batch_folder: Optional batch folder path from unified scheduler
        """

        # Start timing
        start_time = time.time()
        processing_success = False

        try:

            logger.info("Starting call recording processing cycle")
            logger.info(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            input_folder = self.folder_paths.get("input_folder")
            if not input_folder or not os.path.exists(input_folder):
                logger.error(f"Input folder not found: {input_folder}")
                return

            # Get ALL audio files to process (don't check if already processed)
            total_files_to_process = []
            file_discovery_start = time.time()

            # First, check for audio files directly in the input folder
            direct_files = [
                f
                for f in os.listdir(input_folder)
                if os.path.isfile(os.path.join(input_folder, f))
                and f.lower().endswith((".mp3", ".wav", ".m4a"))
            ]

            if direct_files:
                logger.info(
                    f"Found {len(direct_files)} audio files directly in input folder"
                )
                for filename in direct_files:
                    file_path = os.path.join(input_folder, filename)
                    logger.info(f"File found (direct): {filename}")
                    total_files_to_process.append(
                        {
                            "filename": filename,
                            "subfolder": "direct",  # Mark as direct file
                            "filepath": file_path,
                        }
                    )

            # Then look for subfolders in input folder
            subfolders = [
                f
                for f in os.listdir(input_folder)
                if os.path.isdir(os.path.join(input_folder, f))
            ]

            if subfolders:
                logger.info(f"Found {len(subfolders)} subfolders: {subfolders}")

                for subfolder in subfolders:
                    subfolder_path = os.path.join(input_folder, subfolder)
                    logger.debug(f"Checking subfolder: {subfolder}")

                    # Get all audio files in this subfolder
                    files_in_subfolder = [
                        f
                        for f in os.listdir(subfolder_path)
                        if f.lower().endswith((".mp3", ".wav", ".m4a"))
                    ]

                    logger.info(
                        f"   Found {len(files_in_subfolder)} audio files in {subfolder}"
                    )

                    for filename in files_in_subfolder:
                        file_path = os.path.join(subfolder_path, filename)

                        logger.info(f"File found: {filename}")
                        total_files_to_process.append(
                            {
                                "filename": filename,
                                "subfolder": subfolder,
                                "filepath": file_path,
                            }
                        )

            file_discovery_end = time.time()
            discovery_duration = file_discovery_end - file_discovery_start
            logger.info(
                f"File discovery completed in {self._format_duration(discovery_duration)}"
            )

            # If no files to process
            if not total_files_to_process:
                logger.info("No audio files found to process")
                processing_success = True
                return {
                    "success": True,
                    "files_processed": 0,
                    "files_failed": 0,
                    "processed_files": [],
                    "failed_files": [],
                    "batch_folder": (
                        batch_folder if "batch_folder" in locals() else None
                    ),
                    "processing_time": 0,
                }

            # Use provided batch folder or create new one
            if provided_batch_folder:
                batch_folder = provided_batch_folder
                batch_id = "unified"  # Use unified identifier when using shared folder
                logger.info(f"Using provided batch folder: {batch_folder}")
            else:
                # Create batch ID and folder for files (standalone mode)
                batch_id = datetime.now().strftime("%Y%m%d%H%M%S")
                batch_folder = os.path.join(
                    self.folder_paths.get("output_folder"), f"batch_{batch_id}"
                )
                os.makedirs(batch_folder, exist_ok=True)
                logger.info(f"Created new batch folder: {batch_folder}")

            # Use provided batch_run_id or create new one
            if batch_run_id is None:
                # Create single batch_run_log entry for entire batch
                from models.batch_run_log import BatchRunLog
                from models import db

                batch_run = BatchRunLog(
                    batch_config_id=1,
                    start_datetime=datetime.now(timezone.utc),
                    status="PROCESSING",
                    user_id=1,
                    reference_folder="call_recordings",
                    total_rows=len(total_files_to_process),
                    processed_rows=0,
                    createdby=1,
                    lastmodifiedby=1,
                )

                db.session.add(batch_run)
                db.session.flush()
                batch_run_id = batch_run.batch_id
                db.session.commit()

                logger.info(
                    f"Created single batch_run_log entry with batch_id: {batch_run_id} for {len(total_files_to_process)} files"
                )
            else:
                logger.info(
                    f"Using provided batch_run_id: {batch_run_id} for {len(total_files_to_process)} files"
                )

            logger.info(
                f"Created batch ID: {batch_id} for processing {len(total_files_to_process)} files"
            )

            processed_files = []
            failed_files = []
            total_processing_time = 0

            # Process all files using the same batch_id
            for i, file_info in enumerate(total_files_to_process):
                filename = file_info["filename"]
                original_filepath = file_info["filepath"]
                subfolder = file_info["subfolder"]

                logger.info(
                    f"\nProcessing file {i+1}/{len(total_files_to_process)}: {filename}"
                )

                # Start timing for individual file
                file_start_time = time.time()
                processing_path = None

                try:
                    # Step 1: Move file from input to processing folder (only for direct files)
                    if subfolder == "direct":
                        processing_path = self._move_file_to_processing(filename)
                    else:
                        # For files already in subfolders, use original path
                        processing_path = original_filepath
                    
                    # Step 2: Process the file using processing path
                    self._process_single_file(
                        filename, processing_path, batch_folder, subfolder, batch_run_id
                    )

                    # Step 3: Move file from processing to processed folder on success
                    if subfolder == "direct" and processing_path and os.path.exists(processing_path):
                        self._move_file_to_processed(processing_path)
                    elif subfolder == "direct" and processing_path:
                        logger.warning(f"Processing file no longer exists at {processing_path}, skipping move to processed folder")

                    # Calculate file processing time
                    file_end_time = time.time()
                    file_duration = file_end_time - file_start_time
                    total_processing_time += file_duration

                    processed_files.append(filename)
                    logger.info(
                        f"Successfully processed: {filename} in {self._format_duration(file_duration)}"
                    )

                except Exception as e:
                    # Step 3: Move file to error folder on failure
                    try:
                        error_path = processing_path if processing_path else original_filepath
                        if subfolder == "direct" and processing_path and os.path.exists(processing_path):
                            self._move_file_to_error(processing_path, str(e))
                    except Exception as move_error:
                        logger.error(f"Failed to move file to error folder: {move_error}")

                    file_end_time = time.time()
                    file_duration = file_end_time - file_start_time
                    total_processing_time += file_duration

                    logger.error(
                        f"Error processing file {filename} from subfolder {subfolder}: {str(e)}"
                    )
                    logger.error(f"Failed after {self._format_duration(file_duration)}")
                    failed_files.append(
                        {
                            "filename": filename,
                            "subfolder": subfolder,
                            "error": str(e),
                            "processing_time": file_duration,
                        }
                    )

            # Save batch summary with timing information
            batch_summary = {
                "batch_id": batch_id,
                "processed_files": len(processed_files),
                "failed_files": len(failed_files),
                "processed_list": processed_files,
                "failed_list": failed_files,
                "timestamp": datetime.now().isoformat(),
                "total_files_found": len(total_files_to_process),
                "timing": {
                    "file_discovery_time": discovery_duration,
                    "total_processing_time": total_processing_time,
                    "average_time_per_file": (
                        total_processing_time / len(total_files_to_process)
                        if total_files_to_process
                        else 0
                    ),
                },
            }

            summary_path = os.path.join(batch_folder, f"batch_{batch_id}_summary.json")
            with open(summary_path, "w", encoding="utf-8") as f:
                json.dump(batch_summary, f, indent=2)

            logger.info(f"Saved batch summary to {summary_path}")

            # Mark as successful
            processing_success = True

            # Update batch_run_log with final results
            try:
                from models import db
                from models.batch_run_log import BatchRunLog

                # Get the batch_run object by ID (works for both created and provided batch_run_id)
                batch_run = BatchRunLog.query.filter_by(batch_id=batch_run_id).first()
                if batch_run:
                    batch_run.status = "COMPLETED"
                    batch_run.processed_rows = len(processed_files)
                    batch_run.end_datetime = datetime.now(timezone.utc)
                    db.session.commit()
                    logger.info(
                        f"Updated batch_run_log {batch_run_id}: COMPLETED with {len(processed_files)} processed files"
                    )
                else:
                    logger.warning(
                        f"Could not find batch_run_log with ID {batch_run_id}"
                    )
            except Exception as batch_error:
                logger.error(f"Error updating batch_run_log: {str(batch_error)}")

            # Calculate and log timing
            end_time = time.time()
            total_cycle_duration = end_time - start_time

            # Final summary with timing
            logger.info(f"\nBATCH {batch_id} COMPLETED:")
            logger.info(f"Processed: {len(processed_files)} files")
            logger.info(f"Failed: {len(failed_files)} files")

            logger.info(f"\nTIMING SUMMARY:")
            logger.info(
                f"Processing completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            logger.info(
                f"Total cycle time: {self._format_duration(total_cycle_duration)}"
            )
            logger.info(f"File discovery: {self._format_duration(discovery_duration)}")
            logger.info(
                f"Audio processing: {self._format_duration(total_processing_time)}"
            )

            if len(processed_files) > 0:
                avg_per_file = total_processing_time / len(processed_files)
                logger.info(
                    f"Average time per successful file: {self._format_duration(avg_per_file)}"
                )

            if processed_files:
                logger.info(f"Processed files: {processed_files}")

            if failed_files:
                logger.warning(f"Failed files: {[f['filename'] for f in failed_files]}")
                for failed in failed_files:
                    logger.error(
                        f"      - {failed['filename']}: {failed['error']} (took {self._format_duration(failed['processing_time'])})"
                    )

            # Return results for unified scheduler
            return {
                "success": True,
                "files_processed": len(processed_files),
                "files_failed": len(failed_files),
                "processed_files": processed_files,
                "failed_files": failed_files,
                "batch_folder": batch_folder,
                "processing_time": total_processing_time,
            }

        except Exception as e:
            logger.error(f"Error in process_call_recordings: {str(e)}")

            # Update batch_run_log as FAILED
            try:
                from models import db

                if "batch_run" in locals():
                    batch_run.status = "FAILED"
                    batch_run.end_datetime = datetime.now(timezone.utc)
                    batch_run.error_message = str(e)
                    db.session.commit()
                    logger.info(f"Updated batch_run_log: FAILED")
            except Exception as batch_error:
                logger.error(f"Error updating failed batch_run_log: {str(batch_error)}")

            # Return error result
            return {
                "success": False,
                "files_processed": 0,
                "files_failed": 0,
                "processed_files": [],
                "failed_files": [],
                "batch_folder": batch_folder if "batch_folder" in locals() else None,
                "processing_time": 0,
                "error": str(e),
            }
        finally:
            # Calculate final timing
            end_time = time.time()
            total_duration = end_time - start_time

            # Update statistics
            self._update_processing_stats(total_duration, processing_success)

            # Log final timing and statistics
            logger.info(
                f" Processing cycle completed in {self._format_duration(total_duration)}"
            )

            # Log current statistics
            stats = self.get_processing_statistics()
            logger.info(f"Session Statistics:")
            logger.info(f"Total runs: {stats['total_runs']}")
            logger.info(f"Successful: {stats['successful_runs']}")
            logger.info(f"Failed: {stats['failed_runs']}")
            logger.info(f"Fastest run: {stats['fastest_run_formatted']}")
            logger.info(f"Slowest run: {stats['slowest_run_formatted']}")
            if stats["total_runs"] > 0:
                logger.info(
                    f"Average time: {stats['average_processing_time_formatted']}"
                )

            # No lock file cleanup needed

    def _process_single_file(
        self,
        filename: str,
        file_path: str,
        batch_folder: str,
        subfolder: str,
        batch_run_id: int = None,
    ):
        """Process a single audio file with proper file handling"""
        logger.info(f" Processing audio file: {filename} from subfolder: {subfolder}")

        # Validate file exists before processing
        if not os.path.exists(file_path):
            raise Exception(f"File not found: {file_path}")

        base_name = os.path.splitext(filename)[0]

        try:
            # 1. Transcribe audio
            logger.info(f"Step 1: Transcribing audio...")
            transcript = self._transcribe_with_deepgram(file_path)

            if transcript.startswith("Error:"):
                raise Exception(f"Transcription failed: {transcript}")

            # Save transcript
            transcript_path = os.path.join(
                batch_folder,
                f"{base_name}_transcript.txt",
            )
            with open(transcript_path, "w", encoding="utf-8") as f:
                f.write(transcript)
            logger.info(f"Saved transcript to: {transcript_path}")

            # 2. Analyze with Gemini
            logger.info(f"Step 2: Analyzing with Gemini...")
            analysis_result = self._analyze_with_gemini(
                transcript, base_name, batch_folder
            )

            if analysis_result["json"] is None:
                raise Exception(f"Gemini analysis failed: {analysis_result['text']}")

            # Save analysis JSON
            analysis_path = os.path.join(
                batch_folder,
                f"{base_name}_analysis.json",
            )
            with open(analysis_path, "w", encoding="utf-8") as f:
                json.dump(analysis_result["json"], f, indent=2)
            logger.info(f"Saved analysis to: {analysis_path}")

            # 3. Store file info and get batch_log_id
            logger.info(f"Step 3: Storing file info...")
            # Extract batch identifier from folder name for consistency
            batch_identifier = (
                os.path.basename(batch_folder) if batch_folder else "unified"
            )
            fileuploadid, batch_log_id = self._store_file_info(
                filename, file_path, batch_identifier, batch_run_id
            )
            logger.info(
                f"Stored file info - fileuploadid: {fileuploadid}, batch_log_id: {batch_log_id}"
            )

            # 4. Store extracted data
            logger.info(f"Step 4: Storing extracted data...")
            if analysis_result["json"]:
                records_inserted = self._store_extracted_data(
                    fileuploadid, analysis_result["json"], batch_log_id
                )
                logger.info(f"Stored {records_inserted} extracted data records")

            # 5. Transform extracted data to normalized tables
            logger.info(f"Step 5: Transforming to normalized tables...")
            transformation_result = self.transform_extracted_data_to_normalized_tables(
                fileuploadid
            )

            # Log transformation summary
            if transformation_result.get("patient_found"):
                updated_count = transformation_result.get("total_records_updated", 0)
                skipped_count = transformation_result.get("skipped_records", 0)
                logger.info(f"Transformation successful:")
                logger.info(f"Records updated: {updated_count}")
                logger.info(f"Records skipped: {skipped_count}")
                logger.info(
                    f"ADA codes processed: {transformation_result.get('ada_codes_processed', 0)}"
                )
            else:
                errors = transformation_result.get("errors", [])
                logger.warning(f"Transformation skipped: {errors}")

            # Note: File movement is now handled by the main processing loop

            logger.info(f"Successfully completed processing: {filename}")

        except Exception as e:
            logger.error(f"Error processing file {filename}: {str(e)}")
            # Note: Error file movement is now handled by the main processing loop
            raise

    def _get_patients_info_from_records(
        self, extracted_records: List[Dict]
    ) -> List[Dict]:
        """Extract ALL patient info from extracted data records - Modified for multiple patients"""
        logger.debug("Searching for ALL patient_info records in extracted data")

        patients_list = []

        for record in extracted_records:
            if record["field_name"] == "patient_info":
                try:
                    patient_info = json.loads(record["field_value"])
                    patients_list.append(patient_info)
                    logger.debug(f"Found patient info: {patient_info}")
                except json.JSONDecodeError as e:
                    logger.error(f"Error parsing patient_info JSON: {str(e)}")
                    continue

        logger.info(f"Found {len(patients_list)} patients in extracted records")
        return patients_list

    def transform_extracted_data_to_normalized_tables(self, fileuploadid: int) -> Dict:
        """
        Transform extracted data to normalized tables - Complete function with Multi-Patient Support

        Args:
            fileuploadid: ID of the file to process

        Returns:
            Dict: Summary of transformation results
        """
        logger.info(f"Starting data transformation for fileuploadid: {fileuploadid}")

        transformation_summary = {
            "fileuploadid": fileuploadid,
            "total_patients_found": 0,
            "patients_processed": 0,
            "patients_skipped": 0,
            "patient_results": [],  # Track results per patient
            "total_basic_fields_updated": 0,
            "total_ada_codes_processed": 0,
            "total_questions_processed": 0,
            "total_responses_stored": 0,
            "total_records_updated": 0,
            "total_skipped_records": 0,
            "errors": [],
        }

        try:
            # Step 1: Get all extracted data for this file
            extracted_records = self.call_processor_dao.get_extracted_data_by_file(
                fileuploadid
            )
            logger.info(
                f"Found {len(extracted_records)} extracted data records for fileuploadid: {fileuploadid}"
            )

            if not extracted_records:
                logger.warning(
                    f"No extracted data found for fileuploadid: {fileuploadid}"
                )
                transformation_summary["errors"].append("No extracted data found")
                return transformation_summary

            # Step 2: Get ALL patient info from extracted records
            patients_list = self._get_patients_info_from_records(extracted_records)
            transformation_summary["total_patients_found"] = len(patients_list)

            if not patients_list:
                logger.error(
                    f"No patient_info found in extracted data for fileuploadid: {fileuploadid}"
                )
                transformation_summary["errors"].append("No patient_info found")
                return transformation_summary

            logger.info(f"Found {len(patients_list)} patients in extracted data")

            # Step 3: Process each patient individually
            for patient_index, patient_info in enumerate(patients_list):
                logger.info(
                    f"\n=== PROCESSING PATIENT {patient_index + 1}/{len(patients_list)} ==="
                )

                patient_result = {
                    "patient_index": patient_index + 1,
                    "member_id": None,
                    "patient_found": False,
                    "practice_found": False,
                    "insurance_plan_found": False,
                    "basic_fields_updated": 0,
                    "ada_codes_processed": 0,
                    "questions_processed": 0,
                    "responses_stored": 0,
                    "records_updated": 0,
                    "skipped_records": 0,
                    "errors": [],
                }

                # Get member ID for this patient
                member_id = patient_info.get("memberId")
                patient_result["member_id"] = member_id

                if not member_id:
                    error_msg = f"Patient {patient_index + 1} missing memberId"
                    logger.error(error_msg)
                    patient_result["errors"].append(error_msg)
                    transformation_summary["patients_skipped"] += 1
                    transformation_summary["patient_results"].append(patient_result)
                    continue

                logger.info(f"Processing patient with memberId: {member_id}")

                # Step 4: Check if patient exists in database
                patient_record = self.call_processor_dao.find_patient_by_member_id(
                    member_id
                )
                if not patient_record:
                    error_msg = f"Patient with memberId '{member_id}' not found in patient table"
                    logger.warning(error_msg)
                    patient_result["errors"].append(error_msg)
                    transformation_summary["patients_skipped"] += 1
                    transformation_summary["patient_results"].append(patient_result)
                    continue

                patient_result["patient_found"] = True
                patientnum = patient_record["patient_id"]
                logger.info(f"Patient found - patientnum: {patientnum}")

                # Step 5: Get practice relationship for this patient
                practice_relationship = (
                    self.call_processor_dao.get_patient_practice_relationship(
                        patientnum
                    )
                )
                if not practice_relationship:
                    error_msg = (
                        f"No practice relationship found for patientnum {patientnum}"
                    )
                    logger.warning(error_msg)
                    patient_result["errors"].append(error_msg)
                    transformation_summary["patients_skipped"] += 1
                    transformation_summary["patient_results"].append(patient_result)
                    continue

                patient_result["practice_found"] = True
                practiceid = practice_relationship["practiceid"]
                logger.info(f"Practice relationship found - practiceid: {practiceid}")

                # Step 6: Get insurance plan ID for this patient
                insurance_plan_id = self.call_processor_dao.get_insurance_plan_id(
                    patientnum
                )
                if not insurance_plan_id:
                    error_msg = f"No insurance plan found for patientnum {patientnum}"
                    logger.warning(error_msg)
                    patient_result["errors"].append(error_msg)
                    transformation_summary["patients_skipped"] += 1
                    transformation_summary["patient_results"].append(patient_result)
                    continue

                patient_result["insurance_plan_found"] = True
                logger.info(f"Using insurance plan ID: {insurance_plan_id}")

                # Step 7: Filter extracted records for THIS specific patient
                logger.info(
                    f"Filtering extracted records for patient {patient_index + 1} (memberId: {member_id})..."
                )
                patient_specific_records = self._filter_extracted_records_by_patient(
                    extracted_records, patient_info
                )
                logger.info(
                    f"Filtered to {len(patient_specific_records)} records for this patient"
                )

                # Step 8: Process basic details for this patient using filtered records
                logger.info(
                    f"Starting basic details processing for patient {patient_index + 1}..."
                )
                basic_results = self._process_basic_details(
                    patient_specific_records, practiceid, insurance_plan_id
                )
                patient_result["basic_fields_updated"] = basic_results["updated_count"]
                patient_result["skipped_records"] += basic_results["skipped_count"]

                logger.info(
                    f"Basic details completed for patient {patient_index + 1}: {basic_results['updated_count']} updated, {basic_results['skipped_count']} skipped"
                )

                # Step 9: Process ADA code specific details for this patient using filtered records
                logger.info(
                    f"Starting ADA code details processing for patient {patient_index + 1}..."
                )
                ada_results = self._process_ada_code_details(
                    patient_specific_records, practiceid, insurance_plan_id
                )
                patient_result["ada_codes_processed"] = ada_results["codes_processed"]
                patient_result["records_updated"] += ada_results["updated_count"]
                patient_result["skipped_records"] += ada_results["skipped_count"]

                logger.info(
                    f"ADA code details completed for patient {patient_index + 1}: {ada_results['codes_processed']} codes, {ada_results['updated_count']} updated, {ada_results['skipped_count']} skipped"
                )

                # Step 10: Process questions and responses for this patient using filtered records
                logger.info(
                    f"Starting questions and responses processing for patient {patient_index + 1}..."
                )
                questions_results = self._process_questions_and_responses(
                    patient_specific_records, practiceid, insurance_plan_id
                )
                patient_result["questions_processed"] = questions_results[
                    "questions_processed"
                ]
                patient_result["responses_stored"] = questions_results[
                    "responses_stored"
                ]
                patient_result["skipped_records"] += questions_results["skipped_count"]

                # Calculate total records updated for this patient
                patient_result["records_updated"] += patient_result[
                    "basic_fields_updated"
                ]

                logger.info(
                    f"Questions processing completed for patient {patient_index + 1}: {questions_results['questions_processed']} questions, {questions_results['responses_stored']} responses"
                )

                # Step 10: Mark this patient as successfully processed
                transformation_summary["patients_processed"] += 1
                transformation_summary["patient_results"].append(patient_result)

                # Update totals
                transformation_summary["total_basic_fields_updated"] += patient_result[
                    "basic_fields_updated"
                ]
                transformation_summary["total_ada_codes_processed"] += patient_result[
                    "ada_codes_processed"
                ]
                transformation_summary["total_questions_processed"] += patient_result[
                    "questions_processed"
                ]
                transformation_summary["total_responses_stored"] += patient_result[
                    "responses_stored"
                ]
                transformation_summary["total_records_updated"] += patient_result[
                    "records_updated"
                ]
                transformation_summary["total_skipped_records"] += patient_result[
                    "skipped_records"
                ]

                logger.info(
                    f"[SUCCESS] Successfully processed patient {patient_index + 1} (memberId: {member_id})"
                )

            # Step 11: Log final summary for all patients
            logger.info(f"\n=== TRANSFORMATION COMPLETED FOR ALL PATIENTS ===")
            logger.info(
                f"Total patients found: {transformation_summary['total_patients_found']}"
            )
            logger.info(
                f"Patients processed: {transformation_summary['patients_processed']}"
            )
            logger.info(
                f"Patients skipped: {transformation_summary['patients_skipped']}"
            )
            logger.info(
                f"Total basic fields updated: {transformation_summary['total_basic_fields_updated']}"
            )
            logger.info(
                f"Total ADA codes processed: {transformation_summary['total_ada_codes_processed']}"
            )
            logger.info(
                f"Total questions processed: {transformation_summary['total_questions_processed']}"
            )
            logger.info(
                f"Total responses stored: {transformation_summary['total_responses_stored']}"
            )
            logger.info(
                f"Total records updated: {transformation_summary['total_records_updated']}"
            )
            logger.info(
                f"Total records skipped: {transformation_summary['total_skipped_records']}"
            )

            # Log per-patient results
            for patient_result in transformation_summary["patient_results"]:
                if patient_result["patient_found"]:
                    logger.info(
                        f"  Patient {patient_result['patient_index']} (ID: {patient_result['member_id']}): {patient_result['records_updated']} records updated"
                    )
                else:
                    logger.warning(
                        f"  Patient {patient_result['patient_index']} (ID: {patient_result['member_id']}): SKIPPED - {patient_result['errors']}"
                    )

            return transformation_summary

        except Exception as e:
            error_msg = (
                f"Error during transformation for fileuploadid {fileuploadid}: {str(e)}"
            )
            logger.error(error_msg)
            transformation_summary["errors"].append(error_msg)
            return transformation_summary

    def _filter_extracted_records_by_patient(
        self, extracted_records: List[Dict], target_patient_info: Dict
    ) -> List[Dict]:
        """Filter extracted records to only include data for specific patient"""

        target_member_id = target_patient_info.get("memberId")
        target_name = target_patient_info.get("fullName", "").lower().strip()

        logger.info(
            f"Filtering records for patient: {target_name} (ID: {target_member_id})"
        )

        filtered_records = []

        for record in extracted_records:
            field_name = record["field_name"]

            # Always include non-patient-specific data
            if field_name in ["practice_info", "call_details", "additional_info"]:
                filtered_records.append(record)
                logger.debug(f"Including general record: {field_name}")
                continue

            # For patient_info, only include THIS patient's data
            if field_name == "patient_info":
                try:
                    patient_data = json.loads(record["field_value"])
                    record_member_id = patient_data.get("memberId")
                    record_name = patient_data.get("fullName", "").lower().strip()

                    # Match by member ID (primary) or name (fallback)
                    if record_member_id == target_member_id or (
                        record_name and record_name == target_name
                    ):
                        filtered_records.append(record)
                        logger.debug(
                            f"Including patient_info for: {record_name} (ID: {record_member_id})"
                        )
                    else:
                        logger.debug(
                            f"Excluding patient_info for: {record_name} (ID: {record_member_id})"
                        )

                except json.JSONDecodeError as e:
                    logger.warning(f"Error parsing patient_info JSON: {str(e)}")
                    continue

            # For subscriber_info and plan_info - need to check if it belongs to this patient
            elif field_name in ["subscriber_info", "plan_info", "coverage_info"]:
                try:
                    data = json.loads(record["field_value"])

                    # Check if this insurance data mentions our patient
                    if self._insurance_data_belongs_to_patient(
                        data, target_patient_info
                    ):
                        filtered_records.append(record)
                        logger.debug(
                            f"Including {field_name} for patient {target_member_id}"
                        )
                    else:
                        logger.debug(
                            f"Excluding {field_name} - doesn't belong to patient {target_member_id}"
                        )

                except json.JSONDecodeError:
                    # If we can't parse, include it to be safe
                    filtered_records.append(record)
                    continue

            # For procedure_codes - include all (they usually contain multiple patients' data anyway)
            elif field_name == "procedure_codes":
                filtered_records.append(record)
                logger.debug(
                    f"Including procedure_codes (contains data for multiple patients)"
                )

            # For general_questions - include all (they're usually general policy questions)
            elif field_name == "general_questions":
                filtered_records.append(record)
                logger.debug(f"Including general_questions (policy-level data)")

            # For any other field types, include them to be safe
            else:
                filtered_records.append(record)
                logger.debug(f"Including unknown field type: {field_name}")

        logger.info(
            f"Filtered from {len(extracted_records)} to {len(filtered_records)} records for patient {target_member_id}"
        )
        return filtered_records

    def _insurance_data_belongs_to_patient(
        self, insurance_data: Dict, target_patient_info: Dict
    ) -> bool:
        """Check if insurance data belongs to the target patient"""

        target_member_id = target_patient_info.get("memberId")
        target_name = target_patient_info.get("fullName", "").lower().strip()

        # Check if insurance data contains patient identifiers
        insurance_member_id = insurance_data.get("memberId") or insurance_data.get(
            "subscriberId"
        )
        insurance_name = insurance_data.get("subscriberName", "").lower().strip()

        # Match by member ID
        if insurance_member_id and insurance_member_id == target_member_id:
            return True

        # Match by name
        if insurance_name and insurance_name == target_name:
            return True

        # If no clear identifiers, include it (better to include than exclude)
        if not insurance_member_id and not insurance_name:
            return True

        return False

    def _get_patient_info_from_records(
        self, extracted_records: List[Dict]
    ) -> Optional[Dict]:
        """Extract patient info from extracted data records"""
        logger.debug("Searching for patient_info in extracted records")

        for record in extracted_records:
            if record["field_name"] == "patient_info":
                try:
                    patient_info = json.loads(record["field_value"])
                    logger.debug(f"Found patient info: {patient_info}")
                    return patient_info
                except json.JSONDecodeError as e:
                    logger.error(f"Error parsing patient_info JSON: {str(e)}")
                    return None

        logger.warning("No patient_info field found in extracted records")
        return None

    def _process_basic_details(
        self, extracted_records: List[Dict], practiceid: int, insurance_plan_id: int
    ) -> Dict:
        """Process basic insurance/plan details - Fixed logic for proper UPDATE vs INSERT"""
        logger.info(f"=== PROCESSING BASIC DETAILS ===")
        logger.info(
            f"Practice ID: {practiceid}, Insurance Plan ID: {insurance_plan_id}"
        )

        results = {"updated_count": 0, "skipped_count": 0}

        try:
            # Get only configured fields from database
            basic_fields = self.call_processor_dao.get_practice_verification_fields_for_basic_with_master(
                practiceid
            )

            if not basic_fields:
                logger.warning(
                    f"No basic verification fields configured for practiceid: {practiceid}"
                )
                return results

            logger.info(
                f"Found {len(basic_fields)} configured basic verification fields"
            )

            # Process only configured fields
            for field_config in basic_fields:
                practicefieldid = field_config["practicefieldid"]
                master_fieldname = field_config.get("fieldname", "Unknown")
                field_type = field_config.get("field_type", "Basic")

                logger.info(
                    f"Processing configured field: '{master_fieldname}' (ID: {practicefieldid})"
                )

                # Get value from extracted data
                extracted_field_value = self._map_master_field_to_extracted_data(
                    master_fieldname, extracted_records
                )

                if extracted_field_value is None:
                    logger.info(
                        f"No data found for configured field '{master_fieldname}' - SKIPPING"
                    )
                    results["skipped_count"] += 1
                    continue

                logger.info(f"Found extracted value: '{extracted_field_value}'")

                # Check if record exists in values table
                existing_value = (
                    self.call_processor_dao.check_existing_verification_value(
                        insurance_plan_id, practicefieldid
                    )
                )

                if existing_value is not None:
                    # Record exists - check if it needs updating
                    if existing_value not in [
                        "None",
                        "[null]",
                        "null",
                        "",
                        "Calling",
                        "NULL",
                    ]:
                        logger.info(
                            f"Field '{master_fieldname}' already has value '{existing_value}' - SKIPPING"
                        )
                        results["skipped_count"] += 1
                        continue
                    else:
                        # Update existing record (has placeholder value)
                        logger.info(
                            f"Updating existing record with placeholder value '{existing_value}' for '{master_fieldname}'"
                        )
                        success = self.call_processor_dao.update_verification_value(
                            insurance_plan_id,
                            practicefieldid,
                            str(extracted_field_value),
                            adacodeid=None,
                            field_type=field_type,
                        )
                        action = "UPDATED"
                else:
                    # No record exists - create new record for this configured field
                    logger.info(
                        f"No record exists for configured field '{master_fieldname}' - Creating new record"
                    )
                    success = self.call_processor_dao.insert_verification_value(
                        insurance_plan_id,
                        practicefieldid,
                        str(extracted_field_value),
                        adacodeid=None,
                        field_type=field_type,
                    )
                    action = "CREATED"

                if success:
                    logger.info(
                        f"Successfully {action} field '{master_fieldname}' = '{extracted_field_value}'"
                    )
                    results["updated_count"] += 1
                else:
                    logger.error(f"Failed to {action} field '{master_fieldname}'")
                    results["skipped_count"] += 1

            logger.info(f"=== BASIC DETAILS SUMMARY ===")
            logger.info(f"Fields processed: {results['updated_count']}")
            logger.info(f"Fields skipped: {results['skipped_count']}")
            return results

        except Exception as e:
            logger.error(f"Error in _process_basic_details: {str(e)}")
            return results

    def _process_ada_code_details(
        self, extracted_records: List[Dict], practiceid: int, insurance_plan_id: int
    ) -> Dict:
        """Process ADA code specific details - Update benefit columns only"""
        logger.info(f"=== PROCESSING ADA CODE DETAILS ===")
        logger.info(
            f"Practice ID: {practiceid}, Insurance Plan ID: {insurance_plan_id}"
        )

        results = {"codes_processed": 0, "updated_count": 0, "skipped_count": 0}

        try:
            # Get procedure codes from extracted records
            procedure_codes_data = None
            for record in extracted_records:
                if record["field_name"] == "procedure_codes":
                    try:
                        procedure_codes_data = json.loads(record["field_value"])
                        break
                    except json.JSONDecodeError as e:
                        logger.error(f"Error parsing procedure_codes JSON: {str(e)}")
                        return results

            if not procedure_codes_data:
                logger.warning("No procedure_codes found in extracted records")
                return results

            logger.info(
                f"Found {len(procedure_codes_data)} procedure codes in extracted data"
            )

            # Process each ADA code
            for i, procedure in enumerate(procedure_codes_data):
                ada_code = procedure.get("code")
                if not ada_code:
                    logger.warning(f"Procedure {i+1} missing ADA code - SKIPPING")
                    results["skipped_count"] += 1
                    continue

                logger.info(
                    f"Processing ADA code: {ada_code} ({i+1}/{len(procedure_codes_data)})"
                )
                results["codes_processed"] += 1

                # Get configured fields for this ADA code
                ada_fields = self.call_processor_dao.get_practice_verification_fields_for_ada_code(
                    practiceid, ada_code
                )

                if not ada_fields:
                    logger.warning(
                        f"No verification fields configured for ADA code {ada_code} - SKIPPING"
                    )
                    results["skipped_count"] += 1
                    continue

                logger.info(
                    f"Found {len(ada_fields)} configured verification fields for ADA code: {ada_code}"
                )

                # Get coverage data for this ADA code
                coverage_data = procedure.get("coverage", {})
                logger.info(
                    f"Coverage data available for {ada_code}: {list(coverage_data.keys())}"
                )

                adacodeid = ada_fields[0][
                    "adacodeid"
                ]  # Same for all fields of this code

                # Process each configured field for this ADA code
                for field_config in ada_fields:
                    practicefieldid = field_config["practicefieldid"]
                    fieldname = field_config.get("fieldname", "Unknown")
                    field_type = field_config.get("field_type", "Benefit")

                    logger.info(
                        f"Processing field: '{fieldname}' (ID: {practicefieldid}) for ADA {ada_code}"
                    )

                    # Check if record exists
                    existing_value = (
                        self.call_processor_dao.check_existing_verification_value(
                            insurance_plan_id, practicefieldid, adacodeid=adacodeid
                        )
                    )

                    if existing_value is not None:
                        logger.info(
                            f"Found existing record: fieldvalue = '{existing_value}'"
                        )

                        # Prepare benefit columns to update
                        benefit_updates = self._prepare_benefit_updates(
                            coverage_data, ada_code
                        )

                        if not benefit_updates:
                            logger.info(
                                f"No benefit updates needed for ADA {ada_code} field '{fieldname}' - SKIPPING"
                            )
                            results["skipped_count"] += 1
                            continue

                        logger.info(
                            f"Updating benefit columns for ADA {ada_code}: {list(benefit_updates.keys())}"
                        )

                        # Update existing record with benefit columns
                        success = self.call_processor_dao.update_verification_value(
                            insurance_plan_id,
                            practicefieldid,
                            existing_value,
                            adacodeid=adacodeid,
                            field_type=field_type,
                            **benefit_updates,
                        )

                        if success:
                            logger.info(
                                f"Successfully updated benefit columns for ADA {ada_code} field '{fieldname}'"
                            )
                            for key, value in benefit_updates.items():
                                logger.info(f"Updated {key}: {value}")
                            results["updated_count"] += 1
                        else:
                            logger.error(
                                f"Failed to update benefit columns for ADA {ada_code} field '{fieldname}'"
                            )
                            results["skipped_count"] += 1
                    else:
                        # No existing record - create new one
                        logger.info(
                            f"No existing record found for ADA {ada_code} field '{fieldname}' - Creating new record"
                        )

                        # Prepare benefit columns for new record
                        benefit_updates = self._prepare_benefit_updates(
                            coverage_data, ada_code
                        )

                        # Create new record with benefit columns
                        success = self.call_processor_dao.insert_verification_value(
                            insurance_plan_id,
                            practicefieldid,
                            fieldname,
                            adacodeid=adacodeid,
                            field_type=field_type,
                            **benefit_updates,
                        )

                        if success:
                            logger.info(
                                f"Successfully created new record for ADA {ada_code} field '{fieldname}'"
                            )
                            for key, value in benefit_updates.items():
                                logger.info(f"Stored {key}: {value}")
                            results["updated_count"] += 1
                        else:
                            logger.error(
                                f"Failed to create record for ADA {ada_code} field '{fieldname}'"
                            )
                            results["skipped_count"] += 1

            logger.info(f"=== ADA CODE DETAILS SUMMARY ===")
            logger.info(f"Codes processed: {results['codes_processed']}")
            logger.info(f"Fields updated: {results['updated_count']}")
            logger.info(f"Fields skipped: {results['skipped_count']}")
            return results

        except Exception as e:
            logger.error(f"Error in _process_ada_code_details: {str(e)}")
            return results

    def _prepare_benefit_updates(self, coverage_data: Dict, ada_code: str) -> Dict:
        """Prepare benefit columns for update - Only actual benefit columns"""
        benefit_updates = {}

        # 1. Coverage percentage
        if coverage_data.get("percentage"):
            try:
                percentage_str = coverage_data.get("percentage")
                percentage_num = float(percentage_str.replace("%", ""))

                # Cap at 100 to prevent overflow
                if percentage_num > 100:
                    percentage_num = 100.0
                    logger.warning(
                        f"Percentage capped at 100 for ADA {ada_code}: was {percentage_str}"
                    )

                benefit_updates["coveragepercent"] = percentage_num
                benefit_updates["percentage"] = percentage_num
                logger.info(f"Storing percentage: {percentage_str} -> {percentage_num}")
            except Exception as e:
                logger.warning(
                    f"Could not parse percentage '{coverage_data.get('percentage')}': {str(e)}"
                )

        # 2. Frequency
        if coverage_data.get("frequency"):
            benefit_updates["frequency"] = str(coverage_data.get("frequency"))

        # 3. Age limit
        if coverage_data.get("ageLimit"):
            benefit_updates["age_limit"] = str(coverage_data.get("ageLimit"))

        # 4. Deductible
        if coverage_data.get("deductible"):
            benefit_updates["deductible"] = str(coverage_data.get("deductible"))

        # 5. History - Handle date vs text
        if coverage_data.get("history"):
            history_value = str(coverage_data.get("history"))

            # Try to parse as date first
            if self._is_valid_date(history_value):
                benefit_updates["history"] = history_value  # Store in date column
                logger.info(f"Storing history as date: {history_value}")
            else:
                benefit_updates["history_text"] = history_value  # Store in text column
                logger.info(f"Storing history as text: {history_value}")

        # 6. Last service date - Also store in history columns (date vs text)
        # 6. Last service date - Store as proper date object for DATE column
        if coverage_data.get("lastServiceDate"):
            last_service_value = str(coverage_data.get("lastServiceDate"))

            # Try to parse as date first
            # 6. Last service date - Store in both history (DATE) and history_text columns
        if coverage_data.get("lastServiceDate"):
            last_service_value = str(coverage_data.get("lastServiceDate"))

            # Try to parse as date first
            if self._is_valid_date(last_service_value):
                # Convert string to date object for DATE column
                date_obj = self._convert_to_date_object(last_service_value)
                if date_obj:
                    benefit_updates["history"] = (
                        date_obj  # Store as date object in DATE column
                    )
                    logger.info(
                        f"Storing lastServiceDate as history date: {last_service_value} -> {date_obj}"
                    )
                else:
                    logger.warning(
                        f"Failed to convert date '{last_service_value}' - storing as text instead"
                    )
                    benefit_updates["history_text"] = (
                        last_service_value  # Fallback to text column
                    )
            else:
                # If it's text like "No Hx", store in history_text column
                benefit_updates["history_text"] = (
                    last_service_value  # Store in text column
                )
                logger.info(
                    f"Storing lastServiceDate as history text: {last_service_value}"
                )

        # 7. Orthodontics Details (including lifetimeMaximum)
        if coverage_data.get("orthodonticsDetails"):
            orthodontics_details = coverage_data.get("orthodonticsDetails")
            benefit_updates["orthodonticsDetails"] = orthodontics_details
            logger.info(
                f"Including orthodonticsDetails for ADA {ada_code}: {orthodontics_details}"
            )

            # Log specifically if lifetimeMaximum is present
            if orthodontics_details.get("lifetimeMaximum"):
                logger.info(
                    f"Found lifetimeMaximum for ADA {ada_code}: {orthodontics_details.get('lifetimeMaximum')}"
                )

        logger.info(
            f"Prepared benefit updates for ADA {ada_code}: {list(benefit_updates.keys())}"
        )
        return benefit_updates

    def _convert_to_date_object(self, date_string: str):
        """Convert MM/DD/YYYY string to date object for database DATE column"""
        try:
            from datetime import datetime

            # Parse MM/DD/YYYY format
            date_obj = datetime.strptime(date_string.strip(), "%m/%d/%Y")

            # Return date object (not datetime) for DATE column
            return date_obj.date()

        except ValueError:
            logger.error(f"Invalid date format: '{date_string}' - expected MM/DD/YYYY")
            return None
        except Exception as e:
            logger.error(f"Error parsing date '{date_string}': {str(e)}")
            return None

    def _is_valid_date(self, date_string: str) -> bool:
        """Check if string is a valid date format"""
        import re
        from datetime import datetime

        # Common date patterns
        date_patterns = [
            r"^\d{1,2}/\d{1,2}/\d{4}",  # MM/DD/YYYY or M/D/YYYY
            r"^\d{4}-\d{1,2}-\d{1,2}",  # YYYY-MM-DD or YYYY-M-D
            r"^\d{1,2}-\d{1,2}-\d{4}",  # MM-DD-YYYY or M-D-YYYY
        ]

        # Check if it matches date pattern
        for pattern in date_patterns:
            if re.match(pattern, date_string.strip()):
                try:
                    # Try to parse the date to make sure it's valid
                    if "/" in date_string:
                        datetime.strptime(date_string, "%m/%d/%Y")
                    elif "-" in date_string and date_string.startswith("20"):
                        datetime.strptime(date_string, "%Y-%m-%d")
                    else:
                        datetime.strptime(date_string, "%m-%d-%Y")
                    return True
                except ValueError:
                    continue

        return False

    def _map_master_field_to_extracted_data(
        self, master_fieldname: str, extracted_records: List[Dict]
    ):
        """Map master table field name to extracted data value - Enhanced version"""
        logger.info(
            f"      [SEARCH] Searching for master field '{master_fieldname}' in extracted records"
        )

        # Enhanced mapping from master field names to extracted data field names
        field_mapping = {
            # Patient Demographics
            "Patient Name": "fullName",
            "Patient DOB": "dateOfBirth",
            "Date of Birth": "dateOfBirth",
            "ID NUMBER / SSN #": "memberId",
            "Group Number": "groupNumber",
            "Employer Name or Group Name": "groupName",
            "Subscriber Name": "fullName",
            "Subscriber DOB": "dateOfBirth",
            "Relationship": "relationship",
            "Patients Address/ Zip code": "address",
            # Insurance Company Info
            "Insurance Company Name": "company",
            "Insurance Name": "Insurance_company",
            "Insurance Company": "company",
            "Company": "company",
            "Payor ID #": "payorId",
            "Insurance address": "claimAddress",
            "Claim Mailing Address": "claimAddress",
            "Name of the Fee Schedule": "feeSchedule",
            "Fee Schedule": "feeSchedule",
            "Insurance Rep": "representativeName",
            "Insurance Tel#": "phoneNumber",
            # Plan Information
            "Plan Type - PPO/ HMO / Indemnity /Premier /Preferred /Fee Schedule/ Complete": "planType",
            "Plan Type": "planType",
            "Effective Date": "effectiveDate",
            "Effective date": "effectiveDate",
            "Termination Date": "terminationDate",
            "Renewal Type": "renewalType",
            "Plan Year(Calender yr or Contract yr) & Primary /(Secondary&Cont yr start and end date)": "renewalType",
            "Participating or Non Participating": "networkStatus",
            # Plan Benefits - Fixed problematic keys
            "Maximum $": "annualMaximum",
            "Benefit Maximum Amount": "annualMaximum",  # Removed :$
            "Maximum Used": "annualMaximumUsed",  # Removed : $
            "Benefit Maximum Used": "annualMaximumUsed",  # Removed :$
            "Maximum Left": "annualMaximumRemaining",  # Removed :
            "Benefit Maximum Remaining": "annualMaximumRemaining",  # Removed :
            "Deductible": "deductibleIndividual",  # Removed :
            "Family Deductible": "deductibleFamily",  # Removed :
            "Deductible MET & Not Met": "deductibleMet",  # Removed : $
            "Family Deductible MET & Not Met": "familyDeductibleMet",  # Removed : $
            "Deductible Met or Not Met": "deductibleMet",  # Removed :
            "Family Deductible Met or Not Met": "familyDeductibleMet",  # Removed :
            "Deductible Applies to Prev Basic Major": "deductibleAppliesTo",  # Removed :
            # Coverage Percentages
            "Preventive": "preventive",
            "Basic": "basic",
            "Major": "major",
            "Does Preventive Pulls against Maximum Yes No": "preventivePullsAgainstMaximum",  # Removed ? /
            "Coordination of Benefits Standard or Non-Duplicating": "coordinationOfBenefits",  # Fixed spelling, removed :
            # Practice Info
            "Practice Name": "practiceName",
            "Doctors names": "providerName",
            "Provider Name": "providerName",
            "NPI Number": "npi",
            "Network Status": "networkStatus",
            # Call Details
            "Representative Name": "representativeName",
            "Call Date": "callDate",
            "Reference Number": "referenceNumber",
            # Additional fields
            "Appointment Procedure": "appointmentProcedure",
            "Eligibility Indication": "eligibilityIndication",
            "Eligibility Status": "eligibilityStatus",
        }

        # Get the extracted field name from mapping
        extracted_field_name = field_mapping.get(master_fieldname)

        if extracted_field_name:
            logger.info(f"[MAPPED] '{master_fieldname}' -> '{extracted_field_name}'")
            # Search for the value in extracted records
            found_value = self._get_field_from_extracted_data(
                extracted_field_name, extracted_records
            )
            if found_value is not None:
                logger.info(f"FOUND VALUE: '{master_fieldname}' = '{found_value}'")
                return found_value
            else:
                logger.warning(
                    f"MAPPED BUT NOT FOUND: '{master_fieldname}' -> '{extracted_field_name}' (value not found)"
                )
        else:
            logger.warning(
                f"No direct mapping found for master field '{master_fieldname}'"
            )

        # If no mapping found or value not found, try different search strategies
        logger.info(f"Trying advanced search for '{master_fieldname}'")
        advanced_result = self._advanced_field_search(
            master_fieldname, extracted_records
        )
        if advanced_result is not None:
            logger.info(
                f"ADVANCED SEARCH FOUND: '{master_fieldname}' = '{advanced_result}'"
            )
        else:
            logger.warning(
                f"ADVANCED SEARCH FAILED: '{master_fieldname}' not found in any extracted data"
            )

        return advanced_result

    def _advanced_field_search(
        self, master_fieldname: str, extracted_records: List[Dict]
    ):
        """Advanced search for field values using multiple strategies"""
        logger.info(f" Advanced search for '{master_fieldname}'")

        # Strategy 1: Search by partial field name match
        for record in extracted_records:
            try:
                field_data = json.loads(record["field_value"])

                # Skip if it's not a dictionary
                if not isinstance(field_data, dict):
                    continue

                # Try exact match first
                if master_fieldname in field_data:
                    logger.info(
                        f"Exact match found in {record['field_name']}: '{field_data[master_fieldname]}'"
                    )
                    return field_data[master_fieldname]

                # Try case-insensitive match
                for key, value in field_data.items():
                    if key.lower() == master_fieldname.lower():
                        logger.info(f" Case-insensitive match found: {key} = '{value}'")
                        return value

                # Try partial match for specific patterns
                found_value = self._pattern_based_search(
                    master_fieldname, field_data, record["field_name"]
                )
                if found_value is not None:
                    logger.info(
                        f"Pattern match found in {record['field_name']}: '{found_value}'"
                    )
                    return found_value

            except json.JSONDecodeError:
                continue
            except Exception as e:
                logger.warning(
                    f"Error in advanced search for section {record['field_name']}: {str(e)}"
                )
                continue

        # Strategy 2: Search based on field type and context
        context_result = self._context_based_search(master_fieldname, extracted_records)
        if context_result is not None:
            logger.info(f"Context search found: '{context_result}'")
        return context_result

    def _pattern_based_search(
        self, master_fieldname: str, field_data, section_name: str
    ):
        """Search based on specific patterns for known fields"""
        logger.info(
            f"Pattern-based search for '{master_fieldname}' in section '{section_name}'"
        )

        # Skip if field_data is not a dictionary
        if not isinstance(field_data, dict):
            logger.info(
                f"Skipping pattern search - {section_name} is not a dictionary (type: {type(field_data).__name__})"
            )
            return None

        # Handle deductible fields
        if "deductible" in master_fieldname.lower():
            if "met" in master_fieldname.lower():
                # Look for deductible status
                for key, value in field_data.items():
                    if "deductible" in key.lower() and "met" in key.lower():
                        logger.info(f" Deductible status match: {key} = '{value}'")
                        return value
            else:
                # Look for deductible amount
                for key, value in field_data.items():
                    if "deductible" in key.lower() and "met" not in key.lower():
                        logger.info(f"Deductible amount match: {key} = '{value}'")
                        return value

        # Handle maximum fields
        if "maximum" in master_fieldname.lower():
            if "used" in master_fieldname.lower():
                for key, value in field_data.items():
                    if "maximum" in key.lower() and "used" in key.lower():
                        logger.info(f"Maximum used match: {key} = '{value}'")
                        return value
            elif (
                "left" in master_fieldname.lower()
                or "remaining" in master_fieldname.lower()
            ):
                for key, value in field_data.items():
                    if "maximum" in key.lower() and (
                        "remaining" in key.lower() or "left" in key.lower()
                    ):
                        logger.info(f"Maximum remaining match: {key} = '{value}'")
                        return value
            else:
                for key, value in field_data.items():
                    if (
                        "maximum" in key.lower()
                        and "used" not in key.lower()
                        and "remaining" not in key.lower()
                    ):
                        logger.info(f" Maximum amount match: {key} = '{value}'")
                        return value

        # Handle coverage percentage fields
        if master_fieldname.lower() in ["preventive", "basic", "major"]:
            if "coverage" in section_name.lower():
                # Look in coveragePercentages
                if "coveragePercentages" in field_data:
                    coverage_data = field_data["coveragePercentages"]
                    if (
                        isinstance(coverage_data, dict)
                        and master_fieldname.lower() in coverage_data
                    ):
                        logger.info(
                            f"Coverage percentage match: {master_fieldname} = '{coverage_data[master_fieldname.lower()]}'"
                        )
                        return coverage_data[master_fieldname.lower()]

        # Handle plan type field
        if "plan type" in master_fieldname.lower():
            for key, value in field_data.items():
                if "plantype" in key.lower() or "plan_type" in key.lower():
                    logger.info(f"Plan type match: {key} = '{value}'")
                    return value

        return None

    def _get_field_from_extracted_data(
        self, fieldname: str, extracted_records: List[Dict]
    ):
        """Enhanced field search with better logging and multiple strategies"""
        logger.info(f"Searching for field '{fieldname}' in extracted records")

        # Strategy 1: Direct field name search
        for record in extracted_records:
            section_name = record["field_name"]

            try:
                field_data = json.loads(record["field_value"])
                logger.info(f"Searching in section: {section_name}")

                # Search for the fieldname in this record's data
                found_value = self._search_in_json(fieldname, field_data)

                if found_value is not None:
                    logger.info(
                        f"Found '{fieldname}' in {section_name}: '{found_value}'"
                    )
                    return found_value

            except json.JSONDecodeError:
                logger.warning(f"Could not parse section: {section_name}")
                continue

        # Strategy 2: Search with common variations
        field_variations = [
            fieldname.lower(),
            fieldname.replace(" ", ""),
            fieldname.replace(" ", "_"),
            fieldname.replace("_", " "),
            fieldname.replace(":", ""),
            fieldname.title(),
            fieldname.upper(),
        ]

        logger.info(f"Trying field variations: {field_variations}")

        for variation in field_variations:
            for record in extracted_records:
                try:
                    field_data = json.loads(record["field_value"])
                    found_value = self._search_in_json(variation, field_data)
                    if found_value is not None:
                        logger.info(
                            f" Found '{fieldname}' using variation '{variation}': '{found_value}'"
                        )
                        return found_value
                except json.JSONDecodeError:
                    continue

        logger.warning(f"Field '{fieldname}' not found in any extracted records")
        return None

    def _context_based_search(
        self, master_fieldname: str, extracted_records: List[Dict]
    ):
        """Search based on context and field relationships"""
        logger.info(f"Context-based search for '{master_fieldname}'")

        # Create a consolidated data structure from all records
        consolidated_data = {}

        for record in extracted_records:
            try:
                field_data = json.loads(record["field_value"])
                section_name = record["field_name"]
                consolidated_data[section_name] = field_data
            except json.JSONDecodeError:
                continue

        # Search based on field context
        if "effective date" in master_fieldname.lower():
            # Look in insurance or plan_info sections
            for section in ["plan_info", "subscriber_info", "insurance"]:
                if section in consolidated_data:
                    data = consolidated_data[section]
                    for key, value in data.items():
                        if "effective" in key.lower() and "date" in key.lower():
                            logger.info(
                                f"Effective date found in {section}: {key} = '{value}'"
                            )
                            return value

        elif (
            "insurance" in master_fieldname.lower()
            and "name" in master_fieldname.lower()
        ):
            # Look for insurance company name
            for section in ["subscriber_info", "plan_info", "insurance"]:
                if section in consolidated_data:
                    data = consolidated_data[section]
                    if "company" in data:
                        logger.info(
                            f"Insurance company found in {section}: company = '{data['company']}'"
                        )
                        return data["company"]
                    elif "Insurance_company" in data:
                        logger.info(
                            f"Insurance company found in {section}: Insurance_company = '{data['Insurance_company']}'"
                        )
                        return data["Insurance_company"]

        elif "group" in master_fieldname.lower():
            # Look for group information
            for section in ["patient_info", "subscriber_info"]:
                if section in consolidated_data:
                    data = consolidated_data[section]
                    if "groupNumber" in data:
                        logger.info(
                            f"Group number found in {section}: groupNumber = '{data['groupNumber']}'"
                        )
                        return data["groupNumber"]
                    elif "groupName" in data:
                        logger.info(
                            f"Group name found in {section}: groupName = '{data['groupName']}'"
                        )
                        return data["groupName"]

        logger.info(f"No value found for '{master_fieldname}' in any context")
        return None

    def _search_in_json(self, fieldname: str, data, path="") -> any:
        """Recursively search for fieldname in JSON data"""

        if isinstance(data, dict):
            # Direct key match (exact)
            if fieldname in data:
                logger.debug(f"Direct match found at {path}.{fieldname}")
                return data[fieldname]

            # Case-insensitive match
            for key, value in data.items():
                if key.lower() == fieldname.lower():
                    logger.debug(f"Case-insensitive match found at {path}.{key}")
                    return value

            # Partial match (fieldname contains key or vice versa)
            for key, value in data.items():
                if (
                    fieldname.lower() in key.lower() or key.lower() in fieldname.lower()
                ) and len(key) > 2:
                    logger.debug(f"Partial match found at {path}.{key}")
                    return value

            # Recursive search in nested objects
            for key, value in data.items():
                if isinstance(value, (dict, list)):
                    result = self._search_in_json(fieldname, value, f"{path}.{key}")
                    if result is not None:
                        return result

        elif isinstance(data, list):
            # Search in list items
            for i, item in enumerate(data):
                if isinstance(item, (dict, list)):
                    result = self._search_in_json(fieldname, item, f"{path}[{i}]")
                    if result is not None:
                        return result
                # If list item is a simple value, check if it matches fieldname
                elif isinstance(item, (str, int, float, bool)):
                    if str(item).lower() == fieldname.lower():
                        logger.debug(f"List item match found at {path}[{i}]")
                        return item

        return None

    def _process_questions_and_responses(
        self, extracted_records: List[Dict], practiceid: int, insurance_plan_id: int
    ) -> Dict:
        """Process questions and responses - ONLY update response text"""
        logger.info(
            f"=== PROCESSING QUESTIONS AND RESPONSES (UPDATE RESPONSES ONLY) ==="
        )
        logger.info(
            f"Practice ID: {practiceid}, Insurance Plan ID: {insurance_plan_id}"
        )

        results = {"questions_processed": 0, "responses_stored": 0, "skipped_count": 0}

        try:
            # PART 1: Process ADA-specific questions
            procedure_codes_data = None
            for record in extracted_records:
                if record["field_name"] == "procedure_codes":
                    try:
                        procedure_codes_data = json.loads(record["field_value"])
                        break
                    except json.JSONDecodeError as e:
                        logger.error(f"Error parsing procedure_codes JSON: {str(e)}")
                        return results

            if procedure_codes_data:
                logger.info(
                    f"Processing ADA-specific questions from {len(procedure_codes_data)} procedure codes"
                )

                for i, procedure in enumerate(procedure_codes_data):
                    ada_code = procedure.get("code")
                    if not ada_code:
                        continue

                    coverage_data = procedure.get("coverage", {})
                    specific_questions = coverage_data.get("specificQuestions", [])

                    if not specific_questions:
                        logger.info(
                            f"No specific questions found for ADA code {ada_code}"
                        )
                        continue

                    logger.info(
                        f"Processing {len(specific_questions)} questions for ADA code: {ada_code}"
                    )

                    # Get practice field for this ADA code
                    ada_fields = self.call_processor_dao.get_practice_verification_fields_for_ada_code(
                        practiceid, ada_code
                    )

                    if not ada_fields:
                        logger.warning(
                            f"No practice fields for ADA {ada_code} - SKIPPING"
                        )
                        results["skipped_count"] += len(specific_questions)
                        continue

                    practicefieldid = ada_fields[0]["practicefieldid"]

                    # Get ALL questions for this practice field
                    db_questions = (
                        self.call_processor_dao.find_all_questions_for_practicefield(
                            practicefieldid
                        )
                    )

                    if not db_questions:
                        logger.warning(
                            f"No questions configured for practicefieldid {practicefieldid}"
                        )
                        results["skipped_count"] += len(specific_questions)
                        continue

                    # Process each extracted question
                    for j, question_data in enumerate(specific_questions):
                        question_text = question_data.get("question")
                        answer_text = question_data.get("answer")

                        if not question_text or not answer_text:
                            logger.warning(
                                f"Question {j+1} missing text or answer for ADA {ada_code}"
                            )
                            results["skipped_count"] += 1
                            continue

                        logger.info(
                            f"Processing ADA question {j+1}/{len(specific_questions)} for ADA {ada_code}"
                        )
                        logger.info(f"  Question: '{question_text[:80]}...'")
                        logger.info(f"  Answer: '{answer_text[:80]}...'")

                        # Smart matching with database questions
                        matched_question = (
                            self.call_processor_dao.smart_question_matching(
                                question_text, db_questions
                            )
                        )

                        if matched_question:
                            # Update existing response with ONLY the answer text
                            success = self.call_processor_dao.update_existing_response(
                                matched_question["questionid"], answer_text
                            )

                            if success:
                                results["questions_processed"] += 1
                                results["responses_stored"] += 1
                                logger.info(
                                    f"[SUCCESS] Updated ADA question response for {ada_code}"
                                )
                            else:
                                logger.error(
                                    f"[FAILED] Failed to update response for ADA {ada_code}"
                                )
                                results["skipped_count"] += 1
                        else:
                            logger.warning(
                                f"[NO MATCH] No matching question found for ADA {ada_code} question {j+1}"
                            )
                            results["skipped_count"] += 1

            # PART 2: Process General Questions
            logger.info("=== PROCESSING GENERAL QUESTIONS ===")

            general_questions_data = None
            for record in extracted_records:
                if record["field_name"] == "general_questions":
                    try:
                        general_questions_data = json.loads(record["field_value"])
                        break
                    except json.JSONDecodeError as e:
                        logger.error(f"Error parsing general_questions JSON: {str(e)}")

            if general_questions_data:
                logger.info(
                    f"Processing {len(general_questions_data)} general questions"
                )

                # Get all general questions for this practice
                db_general_questions = (
                    self.call_processor_dao.find_all_general_questions(practiceid)
                )

                if not db_general_questions:
                    logger.warning("No general questions configured for this practice")
                    results["skipped_count"] += len(general_questions_data)
                else:
                    for i, question_data in enumerate(general_questions_data):
                        question_text = question_data.get("question")
                        answer_text = question_data.get("answer")
                        category = question_data.get("category")

                        if not question_text or not answer_text:
                            logger.warning(
                                f"General question {i+1} missing text or answer"
                            )
                            results["skipped_count"] += 1
                            continue

                        logger.info(
                            f"Processing general question {i+1}/{len(general_questions_data)}"
                        )
                        logger.info(f"  Category: {category}")
                        logger.info(f"  Question: '{question_text[:80]}...'")
                        logger.info(f"  Answer: '{answer_text[:80]}...'")

                        # Smart matching with database general questions
                        matched_question = (
                            self.call_processor_dao.smart_question_matching(
                                question_text, db_general_questions
                            )
                        )

                        if matched_question:
                            # Update existing response with ONLY the answer text
                            success = self.call_processor_dao.update_existing_response(
                                matched_question["questionid"], answer_text
                            )

                            if success:
                                results["questions_processed"] += 1
                                results["responses_stored"] += 1
                                logger.info(
                                    f"[SUCCESS] Updated general question response"
                                )
                            else:
                                logger.error(
                                    f"[FAILED] Failed to update general response"
                                )
                                results["skipped_count"] += 1
                        else:
                            logger.warning(
                                f"[NO MATCH] No matching general question found for question {i+1}"
                            )
                            results["skipped_count"] += 1
            else:
                logger.info("No general questions found in extracted records")

            # SUMMARY
            logger.info(f"=== QUESTIONS PROCESSING SUMMARY ===")
            logger.info(f"Questions processed: {results['questions_processed']}")
            logger.info(f"Responses updated: {results['responses_stored']}")
            logger.info(f"Questions skipped: {results['skipped_count']}")

            return results

        except Exception as e:
            # Rollback any failed transaction
            try:
                from models import db

                db.session.rollback()
                logger.info("Database transaction rolled back due to error")
            except Exception as rollback_error:
                logger.warning(f"Error during rollback: {rollback_error}")

            logger.error(f"Error in _process_questions_and_responses: {str(e)}")
            return results

    def _move_file_to_processing(self, filename: str) -> str:
        """Move file from input to processing folder"""
        import shutil
        
        input_path = os.path.join(self.folder_paths["input_folder"], filename)
        processing_folder = os.path.join(self.folder_paths["processing_folder"], "call_recording")
        
        # Create processing subfolder if it doesn't exist
        os.makedirs(processing_folder, exist_ok=True)
        
        # Handle duplicate filenames in processing folder
        processing_path = os.path.join(processing_folder, filename)
        base_name, ext = os.path.splitext(filename)
        counter = 1
        
        while os.path.exists(processing_path):
            new_filename = f"{base_name}_{counter}{ext}"
            processing_path = os.path.join(processing_folder, new_filename)
            counter += 1
        
        try:
            shutil.move(input_path, processing_path)
            logger.info(f"Moved {filename} to processing folder: {processing_path}")
            return processing_path
        except Exception as e:
            logger.error(f"Error moving file to processing folder: {str(e)}")
            raise

    def _move_file_to_processed(self, processing_path: str) -> str:
        """Move file from processing to processed folder"""
        import shutil
        
        filename = os.path.basename(processing_path)
        processed_folder = os.path.join(self.folder_paths["processed_folder"], "call_recording")
        
        # Create processed subfolder if it doesn't exist
        os.makedirs(processed_folder, exist_ok=True)
        
        # Handle duplicate filenames in processed folder
        processed_path = os.path.join(processed_folder, filename)
        base_name, ext = os.path.splitext(filename)
        counter = 1
        
        while os.path.exists(processed_path):
            new_filename = f"{base_name}_{counter}{ext}"
            processed_path = os.path.join(processed_folder, new_filename)
            counter += 1
        
        try:
            shutil.move(processing_path, processed_path)
            logger.info(f"Moved {filename} to processed folder: {processed_path}")
            return processed_path
        except Exception as e:
            logger.error(f"Error moving file to processed folder: {str(e)}")
            raise

    def _move_file_to_error(self, file_path: str, error_reason: str = None) -> str:
        """Move file to error folder when processing fails"""
        import shutil
        
        filename = os.path.basename(file_path)
        error_folder = os.path.join(self.folder_paths["error_folder"], "call_recording")
        
        # Create error subfolder if it doesn't exist
        os.makedirs(error_folder, exist_ok=True)
        
        # Handle duplicate filenames in error folder
        error_path = os.path.join(error_folder, filename)
        base_name, ext = os.path.splitext(filename)
        counter = 1
        
        while os.path.exists(error_path):
            new_filename = f"{base_name}_{counter}{ext}"
            error_path = os.path.join(error_folder, new_filename)
            counter += 1
        
        try:
            shutil.move(file_path, error_path)
            logger.info(f"Moved {filename} to error folder: {error_path}")
            
            # Create error report file
            if error_reason:
                error_report_path = error_path + ".error.txt"
                with open(error_report_path, "w", encoding="utf-8") as f:
                    f.write(f"Error processing file: {filename}\n")
                    f.write(f"Timestamp: {datetime.now().isoformat()}\n")
                    f.write(f"Error: {error_reason}\n")
                logger.info(f"Created error report: {error_report_path}")
            
            return error_path
        except Exception as e:
            logger.error(f"Error moving file to error folder: {str(e)}")
            raise
