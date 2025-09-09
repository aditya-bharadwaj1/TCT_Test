import os
import shutil
import json
import sys
from datetime import datetime, timezone, timedelta

# Configure stdout encoding to handle Unicode characters
sys.stdout.reconfigure(encoding='utf-8')

from sqlalchemy import or_
from config.config_loader import load_config
from models import db
from models.ada_code_master import AdaCodeMaster
from models.fileupload import FileUpload
from models.extracted_data import ExtractedData
from models.batch_config import BatchConfig
from models.batch_run_log import BatchRunLog
from models.batch_log import BatchLog
from models.insurance_provider import InsuranceProvider
from models.patient import Patient
from models.eligibility_verification import EligibilityVerification
from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
from models.eligibility_verification_values import EligibilityVerificationValues
from models.patient_practice import PatientPractice
from models.pdf_output import PdfOutput
from models.practice_verification_field import PracticeVerificationField
from models.practice_verification_field_questions import (
    PracticeVerificationFieldQuestion,
)
from models.eligibility_verification_questions_response import (
    EligibilityVerificationQuestionResponse,
)
import logging

from models.template import Template
from models.verification_field import VerificationField

logger = logging.getLogger(__name__)


class PDFProcessingDAO:
    """Data Access Object for PDF Processing with proper separation of concerns"""

    def __init__(self):
        """Initialize DAO with database configuration"""
        logger.info("Initializing PDFProcessingDAO with proper data access separation")
        self.config = load_config()
        self.db_config = self.config["PDF_PROCESSING"]["DATABASE"]

        # Cache for provider IDs to avoid repeated database lookups
        self._provider_id_cache = {}

        logger.info("PDFProcessingDAO initialized successfully")

    # Batch Configuration Management
    def get_or_create_batch_config(self):
        """Get existing batch configuration or create it once as master data"""
        try:
            purpose_code = self.config["PDF_PROCESSING"]["BATCH"]["PURPOSE_CODE"]

            # First, try to find existing batch config
            existing_config = BatchConfig.query.filter_by(
                purpose_code=purpose_code
            ).first()

            if existing_config:
                logger.info(
                    f"Using existing batch_config with ID: {existing_config.batch_config_id}"
                )
                return existing_config.batch_config_id

            # If not found, create new master data entry
            batch_config = BatchConfig(
                purpose_code=purpose_code,
                start_date=datetime.now().date(),
                start_time=datetime.now().time(),
                status="ACTIVE",
                comments="Master configuration for automated PDF/FAX processing with input types",
            )

            db.session.add(batch_config)
            db.session.commit()

            logger.info(
                f"Created new master batch_config entry with ID: {batch_config.batch_config_id}"
            )
            return batch_config.batch_config_id

        except Exception as e:
            logger.error(f"Error getting/creating batch_config: {str(e)}")
            db.session.rollback()
            raise

    def create_batch_run_log(self, batch_config_id):
        """Create batch run log entry using BatchRunLog model"""
        try:
            batch_run_log = BatchRunLog(
                batch_config_id=batch_config_id,
                start_datetime=datetime.now(timezone.utc),
                status="RUNNING",
                user_id=self.db_config["SYSTEM_USER_ID"],
                total_rows=0,
                processed_rows=0,
            )

            db.session.add(batch_run_log)
            db.session.commit()

            logger.info(
                f"Created batch_run_log entry with ID: {batch_run_log.batch_id}"
            )
            return batch_run_log.batch_id

        except Exception as e:
            logger.error(f"Error creating batch_run_log: {str(e)}")
            db.session.rollback()
            raise

    def update_batch_run_log_folder(self, batch_run_id, batch_folder_name):
        """Update batch run log with reference folder using model"""
        try:
            batch_run_log = BatchRunLog.query.filter_by(batch_id=batch_run_id).first()
            if batch_run_log:
                batch_run_log.reference_folder = batch_folder_name
                db.session.commit()

        except Exception as e:
            logger.error(f"Error updating batch_run_log folder: {str(e)}")
            db.session.rollback()

    def complete_batch_run_log(
        self, batch_run_id, status, processed_count, failed_count, error_log=None
    ):
        """Complete batch run log entry using model"""
        try:
            batch_run_log = BatchRunLog.query.filter_by(batch_id=batch_run_id).first()
            if batch_run_log:
                end_datetime = datetime.now(timezone.utc)
                duration_minutes = int(
                    (end_datetime - batch_run_log.start_datetime).total_seconds() / 60
                )

                batch_run_log.end_datetime = end_datetime
                batch_run_log.total_execution_time_in_minutes = duration_minutes
                batch_run_log.status = status
                batch_run_log.processed_rows = processed_count
                batch_run_log.total_rows = processed_count + failed_count
                batch_run_log.error_log = error_log

                db.session.commit()

                logger.info(
                    f"Completed batch_run_log entry {batch_run_id} with status: {status}"
                )

        except Exception as e:
            logger.error(f"Error completing batch_run_log: {str(e)}")
            db.session.rollback()

    def get_provider_id_by_name(self, provider_name):
        """Get provider ID from database by name with caching"""
        try:
            # Check cache first
            if not hasattr(self, "_provider_id_cache"):
                self._provider_id_cache = {}

            if provider_name in self._provider_id_cache:
                return self._provider_id_cache[provider_name]

            # Normalize provider name to match database
            provider_mapping = {
                "cigna": "cigna",
                "delta_dental": "Delta Dental",
                "metlife": "metlife",
            }

            db_provider_name = provider_mapping.get(provider_name.lower())
            if not db_provider_name:
                raise ValueError(f"Unknown provider: {provider_name}")

            from models.insurance_provider import InsuranceProvider

            provider = InsuranceProvider.query.filter_by(
                providername=db_provider_name, isactive=True
            ).first()

            if not provider:
                raise ValueError(
                    f"Provider '{db_provider_name}' not found in database or inactive"
                )

            # Cache the result
            self._provider_id_cache[provider_name] = provider.insuranceproviderid

            return provider.insuranceproviderid

        except Exception as e:
            logger.error(f"Error getting provider ID for {provider_name}: {str(e)}")
            raise

    def get_all_active_providers(self):
        """Get all active insurance providers"""
        try:
            providers = InsuranceProvider.query.filter_by(isactive=True).all()
            return [
                {
                    "id": p.insuranceproviderid,
                    "name": p.providername,
                    "phone": p.phonenumber,
                    "email": p.email,
                    "website": p.website,
                }
                for p in providers
            ]
        except Exception as e:
            logger.error(f"Error getting active providers: {str(e)}")
            return []

    # File Management
    def create_file_record(self, file_path, input_type, provider, batch_folder):
        """Create database record for uploaded file"""
        try:
            filename = os.path.basename(file_path)

            new_record = FileUpload(
                uploadfilename=filename,
                uploadfiletype="PDF",
                filerecordtype=f"{self.db_config['FILE_RECORD_TYPE']}_{input_type.title()}_{provider.title()}",
                filelocation=f"processing/{input_type}/{provider}/{filename}",  # Temporary location
                createdby=self.db_config["SYSTEM_USER_ID"],
                lastmodifiedby=self.db_config["SYSTEM_USER_ID"],
            )

            db.session.add(new_record)
            db.session.commit()

            logger.debug(
                f"Created file record for {filename} with ID: {new_record.fileuploadid}"
            )
            return new_record.fileuploadid

        except Exception as e:
            logger.error(f"File record creation failed: {str(e)}")
            db.session.rollback()
            raise

    def update_file_location_and_status(
        self, file_upload_id, relative_path, status, input_type, provider
    ):
        """Update file location and status using FileUpload model"""
        try:
            file_upload = FileUpload.query.filter_by(
                fileuploadid=file_upload_id
            ).first()
            if file_upload:
                # Update file location with relative path
                file_upload.filelocation = f"output/{relative_path}"

                # Update file record type with status and input type
                base_type = f"{self.db_config['FILE_RECORD_TYPE']}_{input_type.title()}_{provider.title()}"
                file_upload.filerecordtype = f"{base_type}_{status.title()}"

                file_upload.lastmodifiedby = self.db_config["SYSTEM_USER_ID"]
                file_upload.lastupdateddate = datetime.now(timezone.utc)

                db.session.commit()
                logger.debug(
                    f"Updated file location for ID {file_upload_id}: {relative_path}"
                )

        except Exception as e:
            logger.error(f"File location/status update failed: {str(e)}")
            db.session.rollback()

    def create_batch_log_entry(
        self, batch_run_id, filename, status, error_message, provider_id, input_type
    ):
        """Create individual file batch log entry and return the batch_log.id"""
        try:
            # FIXED: Truncate error message to fit database constraint
            truncated_error = None
            if error_message:
                # Limit to 450 characters to be safe (field is 500 chars)
                truncated_error = (
                    str(error_message)[:450] + "..."
                    if len(str(error_message)) > 450
                    else str(error_message)
                )

            batch_log = BatchLog(
                batch_log_id=batch_run_id,  # This links to batch_run_log.batch_id
                file_name=filename,
                status=status,
                input_type=input_type,
                provider_id=provider_id,
                error=truncated_error,  # FIXED: Use truncated error
                practice_id=None,
                patient_id=None,
            )

            db.session.add(batch_log)
            db.session.flush()  # Flush to get the ID without committing

            batch_log_entry_id = batch_log.id  # Get the primary key (batch_log.id)

            db.session.commit()

            logger.debug(
                f"Created batch log entry for {filename} in batch {batch_run_id}, entry ID: {batch_log_entry_id}"
            )

            # Return the batch_log.id so it can be used in extracted_data
            return batch_log_entry_id

        except Exception as e:
            logger.error(f"Error creating batch_log entry: {str(e)}")
            db.session.rollback()
            raise

    def store_extracted_data(
        self,
        file_upload_id,
        provider,
        input_type,
        gemini_results,
        batch_log_entry_id=None,
    ):
        """
        Store provider-specific extraction results with proper batch_log linking
        ENHANCED: Now handles both success and failure cases
        """
        try:
            records_created = 0
            current_time = datetime.now(timezone.utc)

            # Get provider ID
            provider_id = self.get_provider_id_by_name(provider)

            # Handle different result types (success, failure, exception)
            is_failure = gemini_results.get(
                "processing_failed", False
            ) or gemini_results.get("exception", False)
            is_success = gemini_results.get("success", not is_failure)

            # Handle confidence_score properly
            confidence_score = gemini_results.get("confidence_score", 0.0)
            if isinstance(confidence_score, str):
                try:
                    confidence_score = float(confidence_score)
                except (ValueError, TypeError):
                    confidence_score = 0.0

            # VALIDATION: Ensure batch_log_entry_id exists if provided
            if batch_log_entry_id:
                batch_log_exists = (
                    db.session.query(BatchLog).filter_by(id=batch_log_entry_id).first()
                )
                if not batch_log_exists:
                    logger.error(
                        f"CRITICAL: batch_log_entry_id {batch_log_entry_id} does not exist in batch_log table"
                    )
                    batch_log_entry_id = None

            # Determine what fields to store based on success/failure
            if is_success:
                # SUCCESS CASE: Store normal extraction data
                fields_to_store = {
                    "provider": provider,
                    "input_type": input_type,
                    "detected_provider": gemini_results.get("detected_provider"),
                    "provider_match": str(gemini_results.get("provider_match", True)),
                    "confidence_score": str(confidence_score),
                    "document_type": gemini_results.get("document_type"),
                    "extracted_data_json": json.dumps(
                        gemini_results.get("extracted_data", {})
                    ),
                    "provider_verification": json.dumps(
                        gemini_results.get("provider_verification", {})
                    ),
                    "processing_status": "SUCCESS",
                }
            else:
                # FAILURE CASE: Store failure metadata
                fields_to_store = {
                    "provider": provider,
                    "input_type": input_type,
                    "processing_status": "FAILED",
                    "error_message": gemini_results.get("error", "Unknown error"),
                    "confidence_score": str(confidence_score),
                    "raw_response": gemini_results.get("raw_response", "")[
                        :1000
                    ],  # Limit size
                }

                # If there's any partial data, store it too
                if gemini_results.get("extracted_data"):
                    fields_to_store["partial_extracted_data"] = json.dumps(
                        gemini_results.get("extracted_data", {})
                    )

                if gemini_results.get("detected_provider"):
                    fields_to_store["detected_provider"] = gemini_results.get(
                        "detected_provider"
                    )

                # Mark as exception if it was an exception
                if gemini_results.get("exception"):
                    fields_to_store["processing_status"] = "EXCEPTION"

            # Store all fields
            for field_name, field_value in fields_to_store.items():
                if field_value is not None:
                    record = ExtractedData(
                        fileuploadid=file_upload_id,
                        field_name=field_name,
                        field_value=str(field_value)[
                            :1000
                        ],  # Truncate to fit field size
                        batch_log_id=batch_log_entry_id,
                        input_type=input_type,
                        provider_id=provider_id,
                        confidence_score=confidence_score,
                        status="failed" if is_failure else "processed",
                        action_type=f"{self.db_config['ACTION_TYPE']}_{input_type}_{provider}",
                        created_at=current_time,
                        updated_at=current_time,
                    )
                    db.session.add(record)
                    records_created += 1

            db.session.commit()

            status_text = "FAILURE" if is_failure else "SUCCESS"
            logger.info(
                f"{status_text}: Stored {records_created} extracted_data records with batch_log_id: {batch_log_entry_id}"
            )
            return records_created

        except Exception as e:
            logger.error(
                f"ERROR: Database storage failed for {input_type}/{provider}: {str(e)}"
            )
            db.session.rollback()
            raise

    def store_failure_metadata(
        self,
        file_upload_id,
        provider,
        input_type,
        error_message,
        batch_log_entry_id=None,
    ):
        """
        Specialized method to store failure metadata
        """
        try:
            failure_data = {
                "success": False,
                "error": error_message,
                "provider": provider,
                "input_type": input_type,
                "processing_failed": True,
                "confidence_score": 0.0,
            }

            return self.store_extracted_data(
                file_upload_id, provider, input_type, failure_data, batch_log_entry_id
            )

        except Exception as e:
            logger.error(f"Failed to store failure metadata: {str(e)}")
            return 0

    def _store_provider_data_in_database(
        self,
        file_upload_id,
        provider,
        input_type,
        gemini_results,
        batch_log_entry_id=None,
        filename=None,
    ):
        """
        CRITICAL: Update eligibility_verification_values table for existing verification records
        ENHANCED: Now processes both ADA codes and coverage fields
        FIXED: Validate batch_log_entry_id before using it
        """
        try:
            logger.info(f"Using file name1:::{filename}")
            logger.info(
                f"Starting _store_provider_data_in_database for provider: {provider}, input_type: {input_type}, batch_log_entry_id: {batch_log_entry_id}"
            )

            # VALIDATION: Ensure batch_log_entry_id exists
            if batch_log_entry_id:
                batch_log_exists = (
                    db.session.query(BatchLog).filter_by(id=batch_log_entry_id).first()
                )
                if not batch_log_exists:
                    logger.error(
                        f"CRITICAL: batch_log_entry_id {batch_log_entry_id} does not exist in batch_log table"
                    )
                    batch_log_entry_id = None  # Set to None to avoid FK violations

            ada_records_updated = 0
            coverage_records_updated = 0
            current_time = datetime.now(timezone.utc)
            logger.info(f"Using file name2:::{filename}")
            # Extract patient information using provider-specific resolution
            patient_id = self._resolve_patient_id(
                provider, input_type, gemini_results, filename
            )  # You'll need filename here

            if not patient_id:
                logger.error("No patient_id found in extracted data - RETURNING 0")
                return 0

            # Normalize patient ID by removing spaces for database lookup
            normalized_patient_id = patient_id.replace(" ", "").strip()
            logger.info(
                f"Normalized patient_id: '{normalized_patient_id}' (original: '{patient_id}')"
            )

            # Find existing patient, practice, verification, and insplan records
            patient, existing_insplan = self._find_patient_and_verification_records(
                normalized_patient_id
            )

            if not patient or not existing_insplan:
                logger.warning(
                    f"Patient or verification records not found for patient_id: '{normalized_patient_id}' - skipping"
                )
                return 0

            # STEP 1: Process ADA procedure codes (EXISTING LOGIC) [DONE]
            procedure_codes = gemini_results.get("extracted_data", {}).get(
                "procedure_codes", []
            )
            logger.info(f"Found {len(procedure_codes)} procedure codes to process")

            for idx, procedure in enumerate(procedure_codes):
                logger.info(f"Processing procedure {idx + 1}/{len(procedure_codes)}")

                ada_code = procedure.get("code")
                if not ada_code:
                    logger.warning("Procedure without code found, skipping")
                    continue

                # Find practice verification field for this ADA code
                practice_field = PracticeVerificationField.query.filter_by(
                    practiceid=existing_insplan.practice_id,
                    code=ada_code,
                    isactive=True,
                ).first()

                if not practice_field:
                    logger.warning(
                        f"No practice field found for ADA code '{ada_code}' - skipping"
                    )
                    continue

                # Find existing verification value for this practice field
                existing_value = EligibilityVerificationValues.query.filter_by(
                    eligibility_verification_insplanid=existing_insplan.iv_insplan_id,
                    practicefieldid=practice_field.practicefieldid,
                ).first()

                if not existing_value:
                    logger.warning(
                        f"No existing verification value found for ADA code '{ada_code}' - skipping"
                    )
                    continue

                # Extract and convert procedure data with provider-specific logic
                field_value = procedure.get("description", "")

                # Provider-specific coverage conversion
                raw_coverage_value = procedure.get("coinsurance") or procedure.get(
                    "insurance"
                )
                detected_provider = gemini_results.get("detected_provider", provider)

                if detected_provider and detected_provider.lower() == "cigna":
                    coverage_percent = self._convert_coinsurance_to_coverage(
                        raw_coverage_value
                    )
                    logger.info(
                        f"CIGNA - Converting coinsurance '{raw_coverage_value}' -> coverage {coverage_percent}%"
                    )
                else:
                    coverage_percent = self._extract_insurance_percentage_direct(
                        raw_coverage_value
                    )
                    logger.info(
                        f"{detected_provider.upper() if detected_provider else provider.upper()} - Using insurance percentage directly {raw_coverage_value} -> {coverage_percent}%"
                    )

                frequency = procedure.get("frequency", "")
                deductible = procedure.get("deductible", "")
                age_limit = procedure.get("age_limits", "")
                provider_source = f"{provider.title()}_{input_type.upper()}"
                history = procedure.get("history", "")
                history_text = procedure.get("history_text", "")
                # Update existing record fields
                if field_value and field_value.strip():
                    existing_value.fieldvalue = field_value

                if coverage_percent is not None:
                    existing_value.coveragepercent = coverage_percent

                if (
                    frequency
                    and str(frequency).strip()
                    and str(frequency).upper() not in ["NONE", "NULL", ""]
                ):
                    existing_value.frequency = frequency

                if deductible and str(deductible).strip():
                    existing_value.deductable = deductible

                if age_limit and str(age_limit).strip():
                    existing_value.age_limit = age_limit

                if history_text and str(history_text).strip():
                    existing_value.history_text = history_text
                if history and str(history).strip():
                    history_value = str(history).strip()

                    # Skip common non-date values
                    if history_value.upper() not in [
                        "NO HX",
                        "NOT FOUND",
                        "NONE",
                        "NULL",
                        "N/A",
                        "",
                    ]:
                        try:
                            # Try to parse and reformat date if it's a valid date
                            # datetime is already imported at module level

                            # Common date formats in extracted data
                            date_formats = [
                                "%m/%d/%Y",
                                "%Y-%m-%d",
                                "%m-%d-%Y",
                                "%d/%m/%Y",
                                "%Y/%m/%d",
                            ]

                            parsed_date = None
                            for fmt in date_formats:
                                try:
                                    parsed_date = datetime.strptime(history_value, fmt)
                                    logger.info(
                                        f"[SUCCESS] Successfully parsed '{history_value}' using format '{fmt}'"
                                    )
                                    break
                                except ValueError:
                                    continue

                            if parsed_date:
                                # CRITICAL FIX: Store as Python date object, not string
                                existing_value.history = (
                                    parsed_date.date()
                                )  # This creates a date object
                                logger.info(
                                    f"Stored as date object: {existing_value.history} (type: {type(existing_value.history)})"
                                )
                            else:
                                # If parsing failed, store in history_text field instead
                                existing_value.history_text = history_value
                                logger.warning(
                                    f"Could not parse date, storing in history_text: '{history_value}'"
                                )

                        except Exception as e:
                            # If any date parsing fails, store in history_text field instead
                            existing_value.history_text = history_value
                            logger.debug(
                                f"Stored unparseable history value in history_text: '{history_value}'"
                            )
                    else:
                        # Store common text values in history_text field instead of history (date) field
                        existing_value.history_text = history_value
                        logger.info(
                            f"Stored non-date history value in history_text: '{history_value}'"
                        )

                # Update tracking fields with VALIDATED batch_log_entry_id
                existing_value.source = provider_source
                existing_value.input_type = input_type
                existing_value.batch_log_id = (
                    batch_log_entry_id  # FIXED: Use validated ID
                )
                existing_value.datecaptured = current_time
                existing_value.lastupdateddate = current_time
                existing_value.lastmodifiedby = self.db_config["SYSTEM_USER_ID"]

                ada_records_updated += 1

            # STEP 2: Process practice-specific coverage fields (NEW LOGIC) ⭐
            coverage_records_updated = self._process_coverage_fields(
                existing_insplan,
                gemini_results,
                provider,
                input_type,
                current_time,
                batch_log_entry_id,
            )

            # Calculate total records updated
            total_records_updated = ada_records_updated + coverage_records_updated

            # Commit all changes
            db.session.commit()
            logger.info(
                f"[SUCCESS] Successfully updated {ada_records_updated} ADA code fields + {coverage_records_updated} coverage fields = {total_records_updated} total records for patient {normalized_patient_id}"
            )

            return total_records_updated

        except Exception as e:
            logger.error(
                f"[ERROR] Database storage failed for {provider}/{input_type}: {str(e)}"
            )
            db.session.rollback()
            raise

    # Statistics and Reporting
    def get_enhanced_stats(self):
        """Get enhanced statistics with input type and provider breakdown"""
        try:
            file_record_type = self.db_config["FILE_RECORD_TYPE"]

            stats = {
                "overall": {"total_files": 0, "succeeded_files": 0, "failed_files": 0},
                "by_provider": {},
                "by_input_type": {},
                "by_combination": {},
                "recent_batches": [],
            }

            # Get overall stats
            stats["overall"]["total_files"] = FileUpload.query.filter(
                FileUpload.filerecordtype.like(f"{file_record_type}%")
            ).count()

            stats["overall"]["succeeded_files"] = FileUpload.query.filter(
                FileUpload.filerecordtype.like(f"{file_record_type}%Succeeded")
            ).count()

            stats["overall"]["failed_files"] = FileUpload.query.filter(
                FileUpload.filerecordtype.like(f"{file_record_type}%Failed")
            ).count()

            # Get enabled providers and input types from config
            enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
            enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]

            # Get provider-specific stats
            for provider in enabled_providers:
                succeeded_files = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}%{provider.title()}%Succeeded"
                    )
                ).count()

                failed_files = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}%{provider.title()}%Failed"
                    )
                ).count()

                stats["by_provider"][provider] = {
                    "succeeded_files": succeeded_files,
                    "failed_files": failed_files,
                    "total_files": succeeded_files + failed_files,
                }

            # Get input type-specific stats
            for input_type in enabled_input_types:
                succeeded_files = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}%Succeeded"
                    )
                ).count()

                failed_files = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}%Failed"
                    )
                ).count()

                stats["by_input_type"][input_type] = {
                    "succeeded_files": succeeded_files,
                    "failed_files": failed_files,
                    "total_files": succeeded_files + failed_files,
                }

            # Get combination stats (input_type + provider)
            for input_type in enabled_input_types:
                stats["by_combination"][input_type] = {}
                for provider in enabled_providers:
                    succeeded_files = FileUpload.query.filter(
                        FileUpload.filerecordtype.like(
                            f"{file_record_type}_{input_type.title()}_{provider.title()}%Succeeded"
                        )
                    ).count()

                    failed_files = FileUpload.query.filter(
                        FileUpload.filerecordtype.like(
                            f"{file_record_type}_{input_type.title()}_{provider.title()}%Failed"
                        )
                    ).count()

                    stats["by_combination"][input_type][provider] = {
                        "succeeded_files": succeeded_files,
                        "failed_files": failed_files,
                        "total_files": succeeded_files + failed_files,
                    }

            # Get recent batch information
            recent_batches = (
                db.session.query(BatchRunLog)
                .order_by(BatchRunLog.start_datetime.desc())
                .limit(10)
                .all()
            )

            for batch in recent_batches:
                stats["recent_batches"].append(
                    {
                        "batch_id": batch.batch_id,
                        "start_datetime": (
                            batch.start_datetime.isoformat()
                            if batch.start_datetime
                            else None
                        ),
                        "end_datetime": (
                            batch.end_datetime.isoformat()
                            if batch.end_datetime
                            else None
                        ),
                        "status": batch.status,
                        "total_files": batch.total_rows,
                        "processed_files": batch.processed_rows,
                        "batch_folder": batch.reference_folder,
                    }
                )

            # Calculate success rate
            total = stats["overall"]["total_files"]
            succeeded = stats["overall"]["succeeded_files"]
            stats["overall"]["success_rate"] = (
                round((succeeded / total * 100), 2) if total > 0 else 0.0
            )

            return stats

        except Exception as e:
            logger.error(f"Error getting enhanced statistics: {str(e)}")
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
                "by_combination": {},
                "recent_batches": [],
            }

    def get_batch_details(self, batch_id):
        """Get detailed information about a specific batch"""
        try:
            # Get batch run log details
            batch_run_log = (
                db.session.query(BatchRunLog)
                .join(BatchConfig)
                .filter(BatchRunLog.batch_id == batch_id)
                .first()
            )

            if not batch_run_log:
                return {"success": False, "error": f"Batch {batch_id} not found"}

            # Get individual file details
            batch_logs = (
                db.session.query(BatchLog, InsuranceProvider.providername)
                .join(
                    InsuranceProvider,
                    BatchLog.provider_id == InsuranceProvider.insuranceproviderid,
                )
                .filter(BatchLog.batch_log_id == batch_id)
                .order_by(BatchLog.start_date)
                .all()
            )

            batch_details = {
                "batch_id": batch_run_log.batch_id,
                "batch_config_id": batch_run_log.batch_config_id,
                "start_datetime": (
                    batch_run_log.start_datetime.isoformat()
                    if batch_run_log.start_datetime
                    else None
                ),
                "end_datetime": (
                    batch_run_log.end_datetime.isoformat()
                    if batch_run_log.end_datetime
                    else None
                ),
                "status": batch_run_log.status,
                "total_files": batch_run_log.total_rows,
                "processed_files": batch_run_log.processed_rows,
                "reference_folder": batch_run_log.reference_folder,
                "error_log": batch_run_log.error_log,
                "files": [],
            }

            for batch_log, provider_name in batch_logs:
                batch_details["files"].append(
                    {
                        "file_name": batch_log.file_name,
                        "status": batch_log.status,
                        "input_type": batch_log.input_type,
                        "provider_name": provider_name,
                        "provider_id": batch_log.provider_id,
                        "error": batch_log.error,
                        "processed_at": (
                            batch_log.start_date.isoformat()
                            if batch_log.start_date
                            else None
                        ),
                    }
                )

            return {"success": True, "data": batch_details}

        except Exception as e:
            logger.error(f"Error getting batch details: {str(e)}")
            return {"success": False, "error": f"Failed to get batch details: {str(e)}"}

    def get_recent_batches(self, limit=10):
        """Get recent batch information"""
        try:
            recent_batches = (
                db.session.query(BatchRunLog)
                .join(BatchConfig)
                .order_by(BatchRunLog.start_datetime.desc())
                .limit(limit)
                .all()
            )

            recent_batches_data = []
            for batch in recent_batches:
                recent_batches_data.append(
                    {
                        "batch_id": batch.batch_id,
                        "start_datetime": (
                            batch.start_datetime.isoformat()
                            if batch.start_datetime
                            else None
                        ),
                        "end_datetime": (
                            batch.end_datetime.isoformat()
                            if batch.end_datetime
                            else None
                        ),
                        "status": batch.status,
                        "total_files": batch.total_rows,
                        "processed_files": batch.processed_rows,
                        "batch_folder": batch.reference_folder,
                    }
                )

            return {"success": True, "data": recent_batches_data}

        except Exception as e:
            logger.error(f"Error getting recent batches: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get recent batches: {str(e)}",
            }

    def cleanup_old_batches(self, days_old=30):
        """Clean up old batch folders"""
        try:
            cutoff_date = datetime.now() - timedelta(days=days_old)

            # Get old batch folders
            output_folder = self.config["FOLDERS"]["PDF_PROCESSING"]["OUTPUT"]
            if not os.path.exists(output_folder):
                return {
                    "success": True,
                    "message": "No output folder found",
                    "folders_cleaned": 0,
                }

            folders_cleaned = 0

            for folder_name in os.listdir(output_folder):
                if folder_name.startswith("batch_"):
                    folder_path = os.path.join(output_folder, folder_name)

                    if os.path.isdir(folder_path):
                        # Check folder creation time
                        folder_creation_time = datetime.fromtimestamp(
                            os.path.getctime(folder_path)
                        )

                        if folder_creation_time < cutoff_date:
                            try:
                                shutil.rmtree(folder_path)
                                folders_cleaned += 1
                                logger.info(
                                    f"Cleaned up old batch folder: {folder_name}"
                                )
                            except Exception as e:
                                logger.error(
                                    f"Error cleaning up folder {folder_name}: {str(e)}"
                                )

            return {
                "success": True,
                "message": f"Cleaned up {folders_cleaned} old batch folders",
                "folders_cleaned": folders_cleaned,
            }

        except Exception as e:
            logger.error(f"Error during batch cleanup: {str(e)}")
            return {"success": False, "error": f"Batch cleanup failed: {str(e)}"}

    # Input Type and Provider Statistics
    def get_statistics_by_input_type(self, input_type):
        """Get statistics for a specific input type"""
        try:
            file_record_type = self.db_config["FILE_RECORD_TYPE"]

            stats = {"input_type": input_type, "overall": {}, "by_provider": {}}

            # Get overall stats for this input type
            succeeded_files = FileUpload.query.filter(
                FileUpload.filerecordtype.like(
                    f"{file_record_type}_{input_type.title()}%Succeeded"
                )
            ).count()

            failed_files = FileUpload.query.filter(
                FileUpload.filerecordtype.like(
                    f"{file_record_type}_{input_type.title()}%Failed"
                )
            ).count()

            total_files = succeeded_files + failed_files
            stats["overall"] = {
                "total_files": total_files,
                "succeeded_files": succeeded_files,
                "failed_files": failed_files,
                "success_rate": (
                    round((succeeded_files / total_files * 100), 2)
                    if total_files > 0
                    else 0.0
                ),
            }

            # Get provider breakdown for this input type
            enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
            for provider in enabled_providers:
                succeeded = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}_{provider.title()}%Succeeded"
                    )
                ).count()

                failed = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}_{provider.title()}%Failed"
                    )
                ).count()

                total = succeeded + failed
                stats["by_provider"][provider] = {
                    "total_files": total,
                    "succeeded_files": succeeded,
                    "failed_files": failed,
                    "success_rate": (
                        round((succeeded / total * 100), 2) if total > 0 else 0.0
                    ),
                }

            return {"success": True, "data": stats}

        except Exception as e:
            logger.error(
                f"Error getting statistics for input type {input_type}: {str(e)}"
            )
            return {
                "success": False,
                "error": f"Failed to get statistics for input type {input_type}: {str(e)}",
            }

    def get_statistics_by_provider(self, provider):
        """Get statistics for a specific provider"""
        try:
            file_record_type = self.db_config["FILE_RECORD_TYPE"]

            stats = {"provider": provider, "overall": {}, "by_input_type": {}}

            # Get overall stats for this provider
            succeeded_files = FileUpload.query.filter(
                FileUpload.filerecordtype.like(
                    f"{file_record_type}%{provider.title()}%Succeeded"
                )
            ).count()

            failed_files = FileUpload.query.filter(
                FileUpload.filerecordtype.like(
                    f"{file_record_type}%{provider.title()}%Failed"
                )
            ).count()

            total_files = succeeded_files + failed_files
            stats["overall"] = {
                "total_files": total_files,
                "succeeded_files": succeeded_files,
                "failed_files": failed_files,
                "success_rate": (
                    round((succeeded_files / total_files * 100), 2)
                    if total_files > 0
                    else 0.0
                ),
            }

            # Get input type breakdown for this provider
            enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]
            for input_type in enabled_input_types:
                succeeded = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}_{provider.title()}%Succeeded"
                    )
                ).count()

                failed = FileUpload.query.filter(
                    FileUpload.filerecordtype.like(
                        f"{file_record_type}_{input_type.title()}_{provider.title()}%Failed"
                    )
                ).count()

                total = succeeded + failed
                stats["by_input_type"][input_type] = {
                    "total_files": total,
                    "succeeded_files": succeeded,
                    "failed_files": failed,
                    "success_rate": (
                        round((succeeded / total * 100), 2) if total > 0 else 0.0
                    ),
                }

            return {"success": True, "data": stats}

        except Exception as e:
            logger.error(f"Error getting statistics for provider {provider}: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get statistics for provider {provider}: {str(e)}",
            }

    # Batch Log Queries
    def get_batch_logs_by_input_type(self, input_type, limit=100):
        """Get batch logs filtered by input type"""
        try:
            batch_logs = (
                db.session.query(BatchLog, InsuranceProvider.providername)
                .join(
                    InsuranceProvider,
                    BatchLog.provider_id == InsuranceProvider.insuranceproviderid,
                )
                .filter(BatchLog.input_type == input_type)
                .order_by(BatchLog.start_date.desc())
                .limit(limit)
                .all()
            )

            logs_data = []
            for batch_log, provider_name in batch_logs:
                logs_data.append(
                    {
                        "batch_log_id": batch_log.batch_log_id,
                        "file_name": batch_log.file_name,
                        "status": batch_log.status,
                        "input_type": batch_log.input_type,
                        "provider_name": provider_name,
                        "provider_id": batch_log.provider_id,
                        "error": batch_log.error,
                        "processed_at": (
                            batch_log.start_date.isoformat()
                            if batch_log.start_date
                            else None
                        ),
                    }
                )

            return {"success": True, "data": logs_data, "count": len(logs_data)}

        except Exception as e:
            logger.error(
                f"Error getting batch logs for input type {input_type}: {str(e)}"
            )
            return {
                "success": False,
                "error": f"Failed to get batch logs for input type {input_type}: {str(e)}",
            }

    def get_batch_logs_by_provider(self, provider_name, limit=100):
        """Get batch logs filtered by provider"""
        try:
            # Get provider ID first
            provider = InsuranceProvider.query.filter_by(
                providername=provider_name, isactive=True
            ).first()

            if not provider:
                return {
                    "success": False,
                    "error": f"Provider {provider_name} not found",
                }

            batch_logs = (
                db.session.query(BatchLog)
                .filter(BatchLog.provider_id == provider.insuranceproviderid)
                .order_by(BatchLog.start_date.desc())
                .limit(limit)
                .all()
            )

            logs_data = []
            for batch_log in batch_logs:
                logs_data.append(
                    {
                        "batch_log_id": batch_log.batch_log_id,
                        "file_name": batch_log.file_name,
                        "status": batch_log.status,
                        "input_type": batch_log.input_type,
                        "provider_name": provider_name,
                        "provider_id": batch_log.provider_id,
                        "error": batch_log.error,
                        "processed_at": (
                            batch_log.start_date.isoformat()
                            if batch_log.start_date
                            else None
                        ),
                    }
                )

            return {"success": True, "data": logs_data, "count": len(logs_data)}

        except Exception as e:
            logger.error(
                f"Error getting batch logs for provider {provider_name}: {str(e)}"
            )
            return {
                "success": False,
                "error": f"Failed to get batch logs for provider {provider_name}: {str(e)}",
            }

    def get_extracted_data_by_file(self, file_upload_id):
        """Get all extracted data for a specific file"""
        try:
            extracted_data = ExtractedData.query.filter_by(
                fileuploadid=file_upload_id
            ).all()

            data_list = []
            for data in extracted_data:
                data_list.append(
                    {
                        "extracted_data_id": data.extracted_data_id,
                        "field_name": data.field_name,
                        "field_value": data.field_value,
                        "input_type": data.input_type,
                        "provider_id": data.provider_id,
                        "confidence_score": (
                            float(data.confidence_score)
                            if data.confidence_score
                            else 0.0
                        ),
                        "status": data.status,
                        "action_type": data.action_type,
                        "created_at": (
                            data.created_at.isoformat() if data.created_at else None
                        ),
                        "updated_at": (
                            data.updated_at.isoformat() if data.updated_at else None
                        ),
                    }
                )

            return {"success": True, "data": data_list, "count": len(data_list)}

        except Exception as e:
            logger.error(
                f"Error getting extracted data for file {file_upload_id}: {str(e)}"
            )
            return {
                "success": False,
                "error": f"Failed to get extracted data for file {file_upload_id}: {str(e)}",
            }

    # Utility Methods
    def validate_input_type(self, input_type):
        """Validate if input type is enabled"""
        enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]
        return input_type in enabled_input_types

    def validate_provider(self, provider):
        """Validate if provider is enabled"""
        enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
        return provider in enabled_providers

    def get_configuration_summary(self):
        """Get current configuration summary"""
        return {
            "enabled_input_types": self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"],
            "enabled_providers": self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"],
            "mismatch_handling": self.config["PDF_PROCESSING"]["MISMATCH_HANDLING"],
            "database_config": {
                "file_record_type": self.db_config["FILE_RECORD_TYPE"],
                "action_type": self.db_config["ACTION_TYPE"],
                "system_user_id": self.db_config["SYSTEM_USER_ID"],
            },
            "batch_config": {
                "purpose_code": self.config["PDF_PROCESSING"]["BATCH"]["PURPOSE_CODE"],
                "cleanup_days": self.config["PDF_PROCESSING"]["BATCH"]["CLEANUP_DAYS"],
                "max_batch_size": self.config["PDF_PROCESSING"]["BATCH"][
                    "MAX_BATCH_SIZE"
                ],
            },
        }

    def clear_provider_cache(self):
        """Clear the provider ID cache (useful for testing or if providers are updated)"""
        self._provider_id_cache.clear()
        logger.info("Provider ID cache cleared")

    def _store_extracted_data_table(
        self,
        file_upload_id,
        provider,
        input_type,
        gemini_results,
        batch_log_entry_id=None,
    ):
        """Store data in extracted_data table (existing logic)"""
        try:
            records_created = 0
            current_time = datetime.now(timezone.utc)

            # Get provider ID
            provider_id = self.get_provider_id_by_name(provider)

            # Handle confidence_score properly
            confidence_score = gemini_results.get("confidence_score", 0.0)
            if isinstance(confidence_score, str):
                try:
                    confidence_score = float(confidence_score)
                except (ValueError, TypeError):
                    confidence_score = 0.0

            # Store main fields with provider and input type information
            fields_to_store = {
                "provider": provider,
                "input_type": input_type,
                "detected_provider": gemini_results.get("detected_provider"),
                "provider_match": str(gemini_results.get("provider_match", True)),
                "confidence_score": str(confidence_score),
                "document_type": gemini_results.get("document_type"),
                "extracted_data_json": json.dumps(
                    gemini_results.get("extracted_data", {})
                ),
                "provider_verification": json.dumps(
                    gemini_results.get("provider_verification", {})
                ),
                "service_architecture": "true",
            }

            for field_name, field_value in fields_to_store.items():
                if field_value is not None:
                    record = ExtractedData(
                        fileuploadid=file_upload_id,
                        field_name=field_name,
                        field_value=str(field_value)[:1000],
                        batch_log_id=batch_log_entry_id,
                        input_type=input_type,
                        provider_id=provider_id,
                        confidence_score=confidence_score,
                        status="processed",
                        action_type=f"{self.db_config['ACTION_TYPE']}_{input_type}_{provider}",
                        created_at=current_time,
                        updated_at=current_time,
                    )
                    db.session.add(record)
                    records_created += 1

            db.session.commit()
            logger.debug(
                f"Stored {records_created} extracted_data records for {input_type}/{provider}"
            )
            return records_created

        except Exception as e:
            logger.error(
                f"ExtractedData storage failed for {input_type}/{provider}: {str(e)}"
            )
            db.session.rollback()
            raise

    def _find_patient_and_verification_records(self, normalized_patient_id):
        """Find patient and existing verification records with corrected attribute names"""
        try:
            logger.info(f"Starting lookup for patient_id: '{normalized_patient_id}'")

            # Find existing patient
            patient = Patient.query.filter_by(idnumber=normalized_patient_id).first()
            if not patient:
                logger.error(
                    f"Patient with idnumber '{normalized_patient_id}' not found"
                )
                return None, None

            # FIXED: Check which attribute your Patient model actually has
            # Try different possible attribute names
            patient_num = None
            patient_id = None

            if hasattr(patient, "patient_id"):
                patient_num = patient.patient_id
                logger.info(
                    f"Patient found - patient_id: {patient_num}, tenantid: {patient.tenantid}"
                )
            elif hasattr(patient, "patient_id"):
                patient_id = patient.patient_id
                logger.info(
                    f"Patient found - patient_id: {patient_id}, tenantid: {patient.tenantid}"
                )
            elif hasattr(patient, "id"):
                patient_id = patient.id
                logger.info(
                    f"Patient found - id: {patient_id}, tenantid: {patient.tenantid}"
                )
            else:
                logger.error(f"Patient model has no recognized patient ID attribute")
                # Debug: Print all available attributes
                logger.error(
                    f"Available Patient attributes: {[attr for attr in dir(patient) if not attr.startswith('_')]}"
                )
                return None, None

            # Find patient practice using the correct patient identifier
            patient_practice = None
            if patient_num:
                patient_practice = PatientPractice.query.filter_by(
                    patient_id=patient_num
                ).first()
            elif patient_id:
                # Try different possible foreign key names in PatientPractice
                if hasattr(PatientPractice, "patient_id"):
                    patient_practice = PatientPractice.query.filter_by(
                        patient_id=patient_id
                    ).first()
                elif hasattr(PatientPractice, "patientid"):
                    patient_practice = PatientPractice.query.filter_by(
                        patientid=patient_id
                    ).first()

            if not patient_practice:
                logger.error(f"No practice found for patient '{normalized_patient_id}'")
                # Debug: Check PatientPractice attributes
                logger.error(
                    f"Available PatientPractice attributes: {[attr for attr in dir(PatientPractice) if not attr.startswith('_')]}"
                )
                return None, None

            practice_id = patient_practice.practiceid
            tenant_id = patient.tenantid
            logger.info(f"Practice found - practiceid: {practice_id}")

            # Find existing verification using the correct patient identifier
            existing_verification = None
            if patient_num:
                existing_verification = EligibilityVerification.query.filter_by(
                    patient_id=patient_num, practiceid=practice_id, tenantid=tenant_id
                ).first()
            elif patient_id:
                # Try different possible foreign key names in EligibilityVerification
                if hasattr(EligibilityVerification, "patient_id"):
                    existing_verification = EligibilityVerification.query.filter_by(
                        patient_id=patient_id,
                        practiceid=practice_id,
                        tenantid=tenant_id,
                    ).first()
                elif hasattr(EligibilityVerification, "patientid"):
                    existing_verification = EligibilityVerification.query.filter_by(
                        patientid=patient_id, practiceid=practice_id, tenantid=tenant_id
                    ).first()

            if not existing_verification:
                logger.error(
                    f"No existing eligibility_verification record found for patient '{normalized_patient_id}'"
                )
                # Debug: Check EligibilityVerification attributes
                logger.error(
                    f"Available EligibilityVerification attributes: {[attr for attr in dir(EligibilityVerification) if not attr.startswith('_')]}"
                )
                return None, None

            logger.info(
                f"Verification found - verificationid: {existing_verification.verificationid}"
            )

            # Find existing insplan
            existing_insplan = EligibilityVerificationInsPlan.query.filter_by(
                verificationid=existing_verification.verificationid,
                tenantid=tenant_id,
                isactive=True,
            ).first()

            if not existing_insplan:
                logger.error(
                    f"No existing eligibility_verification_insplan record found for patient '{normalized_patient_id}'"
                )
                return None, None

            logger.info(
                f"Insplan found - iv_insplan_id: {existing_insplan.iv_insplan_id}"
            )

            # Add practice_id to insplan for later use
            existing_insplan.practice_id = practice_id

            return patient, existing_insplan

        except Exception as e:
            logger.error(f"Error finding patient and verification records: {str(e)}")
            import traceback

            logger.error(f"Stack trace: {traceback.format_exc()}")
            return None, None

    def _convert_coinsurance_to_coverage(self, coinsurance_data):
        """
        Convert coinsurance percentage to coverage percentage (FOR CIGNA ONLY)
        Example: "20%" -> 80.0 (coverage = 100 - coinsurance)
        """
        try:
            logger.info(
                f"Converting coinsurance data: {coinsurance_data} (type: {type(coinsurance_data)})"
            )

            if not coinsurance_data:
                logger.info(f"No coinsurance data provided")
                return None

            coinsurance_str = None

            # Handle different data types
            if isinstance(coinsurance_data, dict):
                # Try different possible keys in the dictionary
                coinsurance_str = (
                    coinsurance_data.get("member_responsibility_percentage")
                    or coinsurance_data.get("percentage")
                    or coinsurance_data.get("coinsurance")
                    or coinsurance_data.get("value")
                )
            elif isinstance(coinsurance_data, str):
                coinsurance_str = coinsurance_data
            else:
                coinsurance_str = str(coinsurance_data)

            logger.info(f"Extracted coinsurance string: '{coinsurance_str}'")

            # Check for N/A values
            if not coinsurance_str or str(coinsurance_str).upper() in [
                "N/A",
                "NOT MET",
                "NOT APPLICABLE",
                "HISTORY NOT APPLICABLE",
                "NO HX",
                "NOT FOUND",
                "NONE",
                "NULL",
            ]:
                logger.info(f"Coinsurance is N/A or empty: '{coinsurance_str}'")
                return None

            # Extract numeric value from string like "20%" or "20"
            import re

            match = re.search(r"(\d+(?:\.\d+)?)", str(coinsurance_str))
            if match:
                coinsurance = float(match.group(1))
                coverage = 100.0 - coinsurance
                logger.info(
                    f"Converted {coinsurance}% coinsurance to {coverage}% coverage"
                )
                return coverage
            else:
                logger.warning(
                    f"Could not extract numeric value from '{coinsurance_str}'"
                )
                return None

        except Exception as e:
            logger.error(f"Error converting coinsurance '{coinsurance_data}': {str(e)}")
            return None

    def _extract_insurance_percentage_direct(self, insurance_data):
        """
        Extract insurance percentage directly (FOR DELTA DENTAL, METLIFE, etc.)
        Example: "100%" -> 100.0, "50%" -> 50.0, "Not a benefit" -> 0.0
        """
        try:
            logger.info(
                f"Extracting insurance data: {insurance_data} (type: {type(insurance_data)})"
            )

            if not insurance_data:
                logger.info(f"No insurance data provided")
                return None

            insurance_str = None

            # Handle different data types
            if isinstance(insurance_data, dict):
                # Try different possible keys in the dictionary
                insurance_str = (
                    insurance_data.get("percentage")
                    or insurance_data.get("coverage")
                    or insurance_data.get("insurance")
                    or insurance_data.get("value")
                )
            elif isinstance(insurance_data, str):
                insurance_str = insurance_data
            else:
                insurance_str = str(insurance_data)

            logger.info(f"Extracted insurance string: '{insurance_str}'")

            # Handle "Not a benefit" cases
            if str(insurance_str).lower() in [
                "not a benefit",
                "not covered",
                "n/a",
                "not applicable",
                "none",
                "null",
            ]:
                logger.info(f"Insurance not covered: '{insurance_str}' -> 0.0%")
                return 0.0

            # Extract numeric value from string like "100%", "50%"
            import re

            match = re.search(r"(\d+(?:\.\d+)?)", str(insurance_str))
            if match:
                percentage = float(match.group(1))
                logger.info(
                    f"Direct insurance percentage: '{insurance_str}' -> {percentage}%"
                )
                return percentage

            return None

        except Exception as e:
            logger.error(
                f"Error extracting insurance percentage '{insurance_data}': {str(e)}"
            )
            return None

    def _extract_deductible_info(self, deductible_data):
        """Extract deductible information from procedure data - handles both string and dict"""
        try:
            logger.info(
                f"Extracting deductible data: {deductible_data} (type: {type(deductible_data)})"
            )

            if not deductible_data:
                logger.info(f"No deductible data provided")
                return None

            deductible_str = None

            # Handle different data types
            if isinstance(deductible_data, dict):
                # Try different possible keys in the dictionary
                deductible_str = (
                    deductible_data.get("individual_remaining")
                    or deductible_data.get("individual_total")
                    or deductible_data.get("remaining")
                    or deductible_data.get("total")
                    or deductible_data.get("amount")
                    or deductible_data.get("value")
                )
            elif isinstance(deductible_data, str):
                deductible_str = deductible_data
            else:
                deductible_str = str(deductible_data)

            logger.info(f"Extracted deductible string: '{deductible_str}'")

            # Check for N/A values
            if not deductible_str or str(deductible_str).upper() in [
                "N/A",
                "NOT MET",
                "NOT FOUND",
                "NONE",
                "NULL",
                "HISTORY NOT APPLICABLE",
            ]:
                logger.info(f"Deductible is N/A or empty: '{deductible_str}'")
                return None

            logger.info(f"Returning deductible value: '{deductible_str}'")
            return deductible_str

        except Exception as e:
            logger.error(
                f"Error extracting deductible info '{deductible_data}': {str(e)}"
            )
            return None

    def _store_eligibility_verification_values_table(
        self, provider, input_type, gemini_results, batch_log_entry_id=None
    ):
        """Store data in eligibility_verification_values table with detailed logging"""
        try:
            logger.info(
                f" STARTING eligibility_verification_values storage for {input_type}/{provider}"
            )

            records_updated = 0
            current_time = datetime.now(timezone.utc)

            # Get provider ID
            provider_id = self.get_provider_id_by_name(provider)
            logger.info(f" Provider ID resolved: {provider_id} for {provider}")

            # Extract patient information
            patient_info = gemini_results.get("extracted_data", {}).get(
                "patient_info", {}
            )
            patient_id = patient_info.get("patient_id")

            if not patient_id:
                logger.error(
                    f" EV_VALUES: No patient_id found in extracted data for {input_type}/{provider}"
                )
                logger.error(
                    f" EV_VALUES: Available patient_info keys: {list(patient_info.keys())}"
                )
                return 0

            normalized_patient_id = patient_id.replace(" ", "").strip()
            logger.info(
                f" EV_VALUES: Searching for patient_id: '{normalized_patient_id}'"
            )

            # Find existing patient and verification records
            patient, existing_insplan = self._find_patient_and_verification_records(
                normalized_patient_id
            )

            if not patient:
                logger.error(
                    f" EV_VALUES: Patient with idnumber '{normalized_patient_id}' NOT FOUND in database"
                )
                return 0

            if not existing_insplan:
                logger.error(
                    f" EV_VALUES: No verification/insplan records found for patient '{normalized_patient_id}'"
                )
                return 0

            logger.info(
                f" EV_VALUES: Patient and verification records found for '{normalized_patient_id}'"
            )
            logger.info(
                f" EV_VALUES: Patient: {patient.patient_id}, Insplan: {existing_insplan.iv_insplan_id}"
            )

            # Process procedure codes
            procedure_codes = gemini_results.get("extracted_data", {}).get(
                "procedure_codes", []
            )
            logger.info(
                f" EV_VALUES: Found {len(procedure_codes)} procedure codes to process"
            )

            if not procedure_codes:
                logger.warning(
                    f" EV_VALUES: No procedure codes found in extracted data for {input_type}/{provider}"
                )
                logger.warning(
                    f" EV_VALUES: Available extracted_data keys: {list(gemini_results.get('extracted_data', {}).keys())}"
                )
                return 0

            # Track missing ADA codes for reporting
            missing_ada_codes = []
            processed_codes = []
            skipped_codes = []

            for idx, procedure in enumerate(procedure_codes):
                logger.info(
                    f" EV_VALUES: Processing procedure {idx + 1}/{len(procedure_codes)}"
                )

                ada_code = procedure.get("code")
                if not ada_code:
                    logger.warning(
                        f" EV_VALUES: Procedure {idx + 1} without code found, skipping"
                    )
                    skipped_codes.append(f"Procedure {idx + 1}: No code")
                    continue

                logger.info(f" EV_VALUES: Processing ADA code: '{ada_code}'")

                # Check if ADA code exists
                ada_code_record = AdaCodeMaster.query.filter_by(
                    code=ada_code, isactive=True
                ).first()

                if ada_code_record:
                    ada_code_id = ada_code_record.adacodeid
                    logger.info(
                        f" EV_VALUES: ADA code '{ada_code}' found with adacodeid: {ada_code_id}"
                    )
                else:
                    ada_code_id = None
                    missing_ada_codes.append(ada_code)
                    logger.warning(
                        f" EV_VALUES: ADA code '{ada_code}' NOT found in ada_code_master - setting adacodeid=NULL"
                    )

                # Find practice verification field
                practice_field = PracticeVerificationField.query.filter_by(
                    practiceid=existing_insplan.practice_id,
                    code=ada_code,
                    isactive=True,
                ).first()

                if not practice_field:
                    logger.warning(
                        f" EV_VALUES: No practice field found for ADA code '{ada_code}' - skipping"
                    )
                    skipped_codes.append(f"ADA code '{ada_code}': No practice field")
                    continue

                logger.info(
                    f" EV_VALUES: Practice field found for '{ada_code}': {practice_field.practicefieldid}"
                )

                # Find existing verification value
                existing_value = EligibilityVerificationValues.query.filter_by(
                    eligibility_verification_insplanid=existing_insplan.iv_insplan_id,
                    practicefieldid=practice_field.practicefieldid,
                ).first()

                if not existing_value:
                    logger.warning(
                        f" EV_VALUES: No existing verification value found for ADA code '{ada_code}' - skipping"
                    )
                    skipped_codes.append(
                        f"ADA code '{ada_code}': No existing verification value"
                    )
                    continue

                logger.info(
                    f" EV_VALUES: Existing verification value found: {existing_value.verificationvalueid}"
                )

                # Update existing verification value
                updated = self._update_verification_value_record(
                    existing_value,
                    procedure,
                    ada_code_id,
                    provider,
                    input_type,
                    current_time,
                    batch_log_entry_id,
                )

                if updated:
                    records_updated += updated
                    processed_codes.append(ada_code)
                    logger.info(
                        f" EV_VALUES: Successfully updated verification value for ADA code '{ada_code}'"
                    )
                else:
                    logger.error(
                        f" EV_VALUES: Failed to update verification value for ADA code '{ada_code}'"
                    )

            # Final summary logging
            logger.info(f" EV_VALUES: Processing Summary for {input_type}/{provider}:")
            logger.info(f" EV_VALUES: - Total procedures: {len(procedure_codes)}")
            logger.info(f" EV_VALUES: - Successfully processed: {len(processed_codes)}")
            logger.info(f" EV_VALUES: - Skipped: {len(skipped_codes)}")
            logger.info(f" EV_VALUES: - Missing ADA codes: {len(missing_ada_codes)}")
            logger.info(f" EV_VALUES: - Records updated: {records_updated}")

            if processed_codes:
                logger.info(f" EV_VALUES: Processed codes: {processed_codes}")

            if skipped_codes:
                logger.warning(f" EV_VALUES: Skipped codes: {skipped_codes}")

            if missing_ada_codes:
                logger.warning(f" EV_VALUES: Missing ADA codes: {missing_ada_codes}")

            # Commit all changes
            db.session.commit()
            logger.info(
                f" EV_VALUES: Successfully committed {records_updated} eligibility_verification_values records"
            )

            return records_updated

        except Exception as e:
            logger.error(
                f" EV_VALUES: CRITICAL ERROR in eligibility_verification_values storage for {input_type}/{provider}: {str(e)}"
            )
            import traceback

            logger.error(f" EV_VALUES: Stack trace: {traceback.format_exc()}")
            db.session.rollback()
            raise

    def _update_verification_value_record(
        self,
        existing_value,
        procedure,
        ada_code_id,
        provider,
        input_type,
        current_time,
        batch_log_entry_id,
    ):
        """Update existing verification value record with extracted data"""
        try:
            # Get provider ID
            provider_id = self.get_provider_id_by_name(provider)

            logger.info(
                f" UPDATING: Starting update for ADA code: {procedure.get('code')}"
            )
            logger.info(f" UPDATING: Procedure data structure: {procedure}")

            # Extract and convert procedure data with proper error handling
            field_value = procedure.get("description", "")

            # Handle coinsurance data - it might be a string or dict
            coinsurance_data = procedure.get("coinsurance")
            coverage_percent = self._convert_coinsurance_to_coverage(coinsurance_data)

            # Handle frequency data
            frequency_data = procedure.get("frequency")
            if isinstance(frequency_data, dict):
                frequency = frequency_data.get("limitation", "")
            else:
                frequency = str(frequency_data) if frequency_data else ""

            # Handle deductible data - it might be a string or dict
            deductible_data = procedure.get("deductible")
            deductible = self._extract_deductible_info(deductible_data)

            # Handle age limits
            age_limit = procedure.get("age_limits", "")
            if isinstance(age_limit, dict):
                age_limit = str(age_limit.get("limitation", ""))
            else:
                age_limit = str(age_limit) if age_limit else ""

            provider_source = f"{provider.title()}_{input_type.upper()}"

            logger.info(
                f" UPDATING: Extracted values - field_value: '{field_value}', coverage_percent: {coverage_percent}, frequency: '{frequency}', deductible: '{deductible}', age_limit: '{age_limit}'"
            )

            # Update fields if they have values
            if field_value and field_value.strip():
                existing_value.fieldvalue = field_value
                logger.info(f" UPDATING: Updated fieldvalue to '{field_value}'")

            if coverage_percent is not None:
                existing_value.coveragepercent = coverage_percent
                logger.info(f" UPDATING: Updated coveragepercent to {coverage_percent}")

            if (
                frequency
                and str(frequency).strip()
                and str(frequency).upper() not in ["NONE", "NULL", "", "N/A"]
            ):
                existing_value.frequency = frequency
                logger.info(f" UPDATING: Updated frequency to '{frequency}'")

            if (
                deductible
                and str(deductible).strip()
                and str(deductible).upper() not in ["NONE", "NULL", "", "N/A"]
            ):
                existing_value.deductable = deductible
                logger.info(f" UPDATING: Updated deductable to '{deductible}'")

            if (
                age_limit
                and str(age_limit).strip()
                and str(age_limit).upper() not in ["NONE", "NULL", "", "N/A"]
            ):
                existing_value.age_limit = age_limit
                logger.info(f" UPDATING: Updated age_limit to '{age_limit}'")

            # Set adacodeid (can be None for missing codes)
            old_adacodeid = existing_value.adacodeid
            existing_value.adacodeid = ada_code_id
            logger.info(
                f" UPDATING: Updated adacodeid from {old_adacodeid} to {ada_code_id}"
            )

            # Update tracking fields
            existing_value.source = provider_source
            existing_value.input_type = input_type
            existing_value.provider_id = provider_id
            existing_value.batch_log_id = batch_log_entry_id
            existing_value.datecaptured = current_time
            existing_value.lastupdateddate = current_time
            existing_value.lastmodifiedby = self.db_config["SYSTEM_USER_ID"]

            logger.info(
                f" UPDATING: Successfully updated verification value record for ADA code: {procedure.get('code')}"
            )
            return 1

        except Exception as e:
            logger.error(
                f" UPDATING: Error updating verification value record for ADA code {procedure.get('code', 'UNKNOWN')}: {str(e)}"
            )
            import traceback

            logger.error(f" UPDATING: Stack trace: {traceback.format_exc()}")
            return 0

    def _resolve_patient_id(self, provider, input_type, gemini_results, filename):
        """
        Resolve patient ID based on input_type -> provider specific configuration
        """
        try:
            resolution_config = self.config["PDF_PROCESSING"]["PATIENT_ID_RESOLUTION"]
            resolution_method = resolution_config.get(input_type, {}).get(
                provider.lower(), "content"
            )

            logger.info(
                f"Using '{resolution_method}' method for {input_type}/{provider} patient ID resolution"
            )
            logger.info(f"Using file name::: {filename}")
            if resolution_method == "filename":
                patient_id = self._extract_patient_id_from_filename(filename)
                logger.info(f"Extracted patient_id from filename: '{patient_id}'")
                return patient_id
            else:  # resolution_method == 'content' (default)
                patient_info = gemini_results.get("extracted_data", {}).get(
                    "patient_info", {}
                )

                # Provider-specific field mapping for patient ID
                if provider.lower() == "delta_dental":
                    # Delta Dental uses 'member_id' field
                    patient_id = patient_info.get("member_id") or patient_info.get(
                        "patient_id"
                    )
                else:
                    # Default field name for other providers
                    patient_id = patient_info.get("patient_id")

                logger.info(f"Extracted patient_id from content: '{patient_id}'")
                return patient_id

        except Exception as e:
            logger.error(
                f"Error resolving patient_id for {input_type}/{provider}: {str(e)}"
            )
            return None

    def _extract_patient_id_from_filename(self, filename):
        """
        Extract patient ID from filename for MetLife files
        Supports various patterns including alphanumeric IDs
        """
        import re

        try:
            # Remove file extension
            base_name = os.path.splitext(filename)[0]
            logger.debug(f"Extracting patient ID from base filename: '{base_name}'")

            # Pattern 1: metlife variants with numeric ID
            # Matches: metlife_fax_2123, met_life_online_2123, metlife_online_pdf_2123
            pattern1 = r"met[_\s]*life.*?([0-9]+)"
            match1 = re.search(pattern1, base_name, re.IGNORECASE)
            if match1:
                patient_id = match1.group(1).strip()
                logger.info(
                    f"Pattern 1 match - Numeric ID after metlife variant: '{patient_id}'"
                )
                return patient_id

            # Pattern 2: numeric ID before metlife variants
            # Matches: 2123_metlife, 2123_met_life_fax
            pattern2 = r"([0-9]+).*?met[_\s]*life"
            match2 = re.search(pattern2, base_name, re.IGNORECASE)
            if match2:
                patient_id = match2.group(1).strip()
                logger.info(
                    f"Pattern 2 match - Numeric ID before metlife variant: '{patient_id}'"
                )
                return patient_id

            # Pattern 3: Pure numeric ID (entire filename is numbers)
            # Matches: 145612345
            pattern3 = r"^([0-9]+)$"
            match3 = re.search(pattern3, base_name)
            if match3:
                patient_id = match3.group(1).strip()
                logger.info(f"Pattern 3 match - Pure numeric filename: '{patient_id}'")
                return patient_id

            # Pattern 4: Alphanumeric ID (letters + numbers, typically member IDs)
            # Matches: SWV62837930, ABC123456, etc.
            pattern4 = r"^([A-Za-z0-9]+)$"
            match4 = re.search(pattern4, base_name)
            if (
                match4 and len(base_name) >= 6
            ):  # Minimum length check for valid member IDs
                patient_id = match4.group(1).strip()
                logger.info(f"Pattern 4 match - Alphanumeric ID: '{patient_id}'")
                return patient_id

            # Pattern 5: Alphanumeric ID within metlife variants
            # Matches: metlife_SWV62837930, met_life_fax_ABC123
            pattern5 = r"met[_\s]*life.*?([A-Za-z0-9]{6,})"
            match5 = re.search(pattern5, base_name, re.IGNORECASE)
            if match5:
                patient_id = match5.group(1).strip()
                logger.info(
                    f"Pattern 5 match - Alphanumeric ID after metlife variant: '{patient_id}'"
                )
                return patient_id

            logger.warning(f"No patient ID pattern found in filename: '{filename}'")
            return None

        except Exception as e:
            logger.error(
                f"Error extracting patient ID from filename '{filename}': {str(e)}"
            )
            return None

    def _process_coverage_fields(
        self,
        existing_insplan,
        gemini_results,
        provider,
        input_type,
        current_time,
        batch_log_entry_id,
    ):
        """Process practice-specific coverage fields in one simplified method"""
        try:
            records_updated = 0
            practice_id = existing_insplan.practice_id

            logger.info(f"Processing coverage fields for practice {practice_id}")

            # Get coverage data from gemini results
            coverage_status = gemini_results.get("extracted_data", {}).get(
                "coverage_status", {}
            )
            category_coverage = gemini_results.get("extracted_data", {}).get(
                "category_coverage", {}
            )
            plan_info = gemini_results.get("extracted_data", {}).get("plan_info", {})

            # Check if coverage percentages are in coverage_status (Cigna structure)
            coverage_percentages_in_status = any(
                key in coverage_status for key in ["basic", "major", "preventive"]
            )
            logger.info(
                f"Coverage percentages in coverage_status: {coverage_percentages_in_status}"
            )

            # Get all practice coverage fields (non-ADA codes) - Fixed query
            coverage_fields = (
                PracticeVerificationField.query.filter_by(
                    practiceid=practice_id, isactive=True
                )
                .filter(
                    or_(
                        PracticeVerificationField.section == "Insurance Plan",
                        PracticeVerificationField.section == "Provider Details",
                    )
                )
                .all()
            )

            # Process each coverage field - Fixed field access
            for practice_field in coverage_fields:
                # Get field name from verification_field relationship or use practice description
                if (
                    hasattr(practice_field, "verification_field")
                    and practice_field.verification_field
                ):
                    field_name = practice_field.verification_field.fieldname
                else:
                    # Fallback to practice field description or join manually
                    verification_field = VerificationField.query.filter_by(
                        fieldid=practice_field.fieldid
                    ).first()
                    field_name = (
                        verification_field.fieldname
                        if verification_field
                        else practice_field.practice_field_description or ""
                    )

                if not field_name:
                    logger.debug(
                        f"No field name found for practice field {practice_field.practicefieldid}"
                    )
                    continue

                field_name_lower = field_name.lower()
                extracted_value = ""

                # Match field to extracted data based on field name keywords
                if "maximum" in field_name_lower:
                    benefit_max = coverage_status.get("benefit_maximums", {}).get(
                        "individual_yearly", {}
                    )

                    if "used" in field_name_lower or "utilized" in field_name_lower:
                        # Calculate used: total - remaining
                        total_str = (
                            benefit_max.get("total", "")
                            .replace("$", "")
                            .replace(",", "")
                        )
                        remaining_str = (
                            benefit_max.get("remaining", "")
                            .replace("$", "")
                            .replace(",", "")
                        )
                        try:
                            if total_str and remaining_str:
                                used = float(total_str) - float(remaining_str)
                                extracted_value = (
                                    f"${used:,.2f}" if used >= 0 else "$0.00"
                                )
                        except:
                            pass

                    elif "left" in field_name_lower or "remaining" in field_name_lower:
                        extracted_value = benefit_max.get("remaining", "")

                    elif "$" in field_name_lower or "amount" in field_name_lower:
                        extracted_value = benefit_max.get("total", "")

                elif "deductible" in field_name_lower:
                    if "family" in field_name_lower:
                        family_deductible = coverage_status.get("deductibles", {}).get(
                            "family", {}
                        )
                        if "met" in field_name_lower or "status" in field_name_lower:
                            extracted_value = family_deductible.get("met_notmet", "")
                        else:
                            extracted_value = family_deductible.get("total", "")
                    else:
                        individual_deductible = coverage_status.get(
                            "deductibles", {}
                        ).get("individual", {})
                        if "met" in field_name_lower or "status" in field_name_lower:
                            extracted_value = individual_deductible.get(
                                "met_notmet", ""
                            )
                        elif (
                            "appli" in field_name_lower
                            or "applies to" in field_name_lower
                        ):
                            # Handle "Deductible applied to Prev/Basic/Major" or "Deductible Applies to: Prev Basic Major"
                            categories = coverage_status.get("deductibles", {}).get(
                                "categories", []
                            )
                            if categories:
                                # Convert categories to short form: "Basic Restorative" -> "Basic"
                                category_mapping = {
                                    "Basic Restorative": "Basic",
                                    "Major Restorative": "Major",
                                    "Diagnostic and Preventive": "Prev",
                                    "Preventive": "Prev",
                                    "Diagnostic": "Prev",
                                }
                                short_categories = []
                                for cat in categories:
                                    mapped_cat = category_mapping.get(cat, cat)
                                    if mapped_cat not in short_categories:
                                        short_categories.append(mapped_cat)
                                extracted_value = " ".join(short_categories)
                                logger.info(
                                    f"Mapped deductible categories {categories} -> '{extracted_value}'"
                                )
                            else:
                                extracted_value = ""
                        else:
                            extracted_value = individual_deductible.get("total", "")

                elif field_name_lower in ["preventive", "basic", "major"]:
                    # Check coverage_status first (Cigna structure), then category_coverage (other providers)
                    if coverage_percentages_in_status:
                        extracted_value = coverage_status.get(field_name_lower, "")
                        logger.debug(
                            f"Found {field_name_lower} in coverage_status: {extracted_value}"
                        )
                    else:
                        extracted_value = category_coverage.get(field_name_lower, "")
                        logger.debug(
                            f"Found {field_name_lower} in category_coverage: {extracted_value}"
                        )

                elif "routine" in field_name_lower or "prevention" in field_name_lower:
                    # Handle preventive variations
                    if coverage_percentages_in_status:
                        extracted_value = coverage_status.get("preventive", "")
                    else:
                        extracted_value = category_coverage.get("preventive", "")

                elif "restorative" in field_name_lower and "basic" in field_name_lower:
                    # Handle basic restorative variations
                    if coverage_percentages_in_status:
                        extracted_value = coverage_status.get("basic", "")
                    else:
                        extracted_value = category_coverage.get("basic", "")

                elif "restorative" in field_name_lower and "major" in field_name_lower:
                    # Handle major restorative variations
                    if coverage_percentages_in_status:
                        extracted_value = coverage_status.get("major", "")
                    else:
                        extracted_value = category_coverage.get("major", "")

                elif "group number" in field_name_lower:
                    extracted_value = plan_info.get("group_number", "")

                elif "employer" in field_name_lower or "group name" in field_name_lower:
                    extracted_value = plan_info.get("group_name", "")

                # NEW: Plan Info Fields Mapping
                elif "plan type" in field_name_lower:
                    extracted_value = plan_info.get("plan_type", "")

                elif "plan year" in field_name_lower:
                    extracted_value = plan_info.get("plan_year", "")

                elif "effective date" in field_name_lower:
                    # Try both effective_date and coverage_from
                    extracted_value = plan_info.get(
                        "effective_date", ""
                    ) or plan_info.get("coverage_from", "")

                elif (
                    "coverage from" in field_name_lower
                    or "coverage start" in field_name_lower
                ):
                    extracted_value = plan_info.get("coverage_from", "")

                elif (
                    "coverage to" in field_name_lower
                    or "coverage end" in field_name_lower
                ):
                    extracted_value = plan_info.get("coverage_to", "")

                elif (
                    "payor id" in field_name_lower
                    or "payer id" in field_name_lower
                    or "payid" in field_name_lower
                ):
                    extracted_value = plan_info.get("payid", "")

                elif (
                    "insurance address" in field_name_lower
                    or "claim address" in field_name_lower
                    or (
                        "address" in field_name_lower
                        and "patient" not in field_name_lower
                    )
                ):
                    extracted_value = plan_info.get("address", "")

                elif (
                    "network" in field_name_lower and "in" not in field_name_lower
                ):  # Avoid "in network" fields
                    extracted_value = plan_info.get("network", "")

                # Update field if we found a value
                if extracted_value and str(extracted_value).strip():
                    existing_value = EligibilityVerificationValues.query.filter_by(
                        eligibility_verification_insplanid=existing_insplan.iv_insplan_id,
                        practicefieldid=practice_field.practicefieldid,
                    ).first()

                    if existing_value:
                        existing_value.fieldvalue = str(extracted_value)
                        existing_value.source = f"{provider}_{input_type}"
                        existing_value.batch_log_id = batch_log_entry_id
                        existing_value.lastupdateddate = current_time
                        existing_value.lastmodifiedby = self.db_config["SYSTEM_USER_ID"]

                        records_updated += 1
                        logger.info(
                            f"[SUCCESS] Updated '{field_name}' = '{extracted_value}'"
                        )

            logger.info(
                f"Practice {practice_id}: Updated {records_updated} coverage fields"
            )
            return records_updated

        except Exception as e:
            logger.error(f"Error processing coverage fields: {str(e)}")
            return 0

    def get_template_for_practice(self, tenant_id: int, practice_id: int) -> dict:
        """
        Get the PDF template file for a specific practice from database - ORM version
        Returns the binary PDF data and template info
        """
        try:
            logger.info(
                f"Fetching template for practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            # ORM query to get template for practice
            template = (
                db.session.query(Template)
                .filter_by(tenantid=tenant_id, practiceid=practice_id)
                .order_by(Template.lastupdateddate.desc())
                .first()
            )

            if not template:
                logger.warning(
                    f"No template found for practice_id: {practice_id}, tenant_id: {tenant_id}"
                )
                return None

            if not template.pdftemplatefile:
                logger.warning(
                    f"Template found but PDF data is empty for practice_id: {practice_id}"
                )
                return None

            logger.info(
                f"Retrieved template: {template.templatename} (ID: {template.templateid}) for practice {practice_id}"
            )

            return {
                "pdf_data": template.pdftemplatefile,
                "template_name": template.templatename,
                "template_id": template.templateid,
            }

        except Exception as e:
            logger.error(f"Error retrieving template: {str(e)}", exc_info=True)
            raise

    def get_verification_field_data(
        self, tenant_id: int, verification_id: int, practice_id: int
    ) -> dict:
        """
        Get verification field data with PDF field label mapping - Pure ORM version
        Returns dict like {'V24.1': {'value': '1/60cm', 'field_type': 'replace'}, 'V24.2': {'value': '100.00', 'field_type': 'replace'}}
        """
        try:
            logger.info(
                f"Fetching field data for verification_id: {verification_id}, practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            # Step 1: Get insurance plan IDs for this verification
            insplan_ids = (
                db.session.query(EligibilityVerificationInsPlan.iv_insplan_id)
                .filter_by(verificationid=verification_id, tenantid=tenant_id)
                .all()
            )

            if not insplan_ids:
                logger.warning(
                    f"No insurance plans found for verification_id: {verification_id}"
                )
                return {}

            insplan_id_list = [plan.iv_insplan_id for plan in insplan_ids]

            # Step 2: Get practice verification fields and their eligibility values using ORM
            field_query = (
                db.session.query(
                    PracticeVerificationField, EligibilityVerificationValues
                )
                .join(
                    EligibilityVerificationValues,
                    PracticeVerificationField.practicefieldid
                    == EligibilityVerificationValues.practicefieldid,
                )
                .filter(
                    EligibilityVerificationValues.eligibility_verification_insplanid.in_(
                        insplan_id_list
                    ),
                    PracticeVerificationField.practiceid == practice_id,
                    PracticeVerificationField.tenantid == tenant_id,
                    PracticeVerificationField.isactive == True,
                    PracticeVerificationField.pdffieldlabel.isnot(None),
                    PracticeVerificationField.pdffieldlabel != "",
                )
            )

            rows = field_query.all()

            if not rows:
                logger.warning(
                    f"No field data found for verification_id: {verification_id}, practice_id: {practice_id}"
                )
                return {}

            # Step 3: Process the results to extract individual PDF field labels and map them
            field_data = {}

            for practice_field, eligibility_values in rows:
                # Parse the PDF field labels (handle formats like "{V24.1, V24.2, V24.3}")
                pdf_field_labels_raw = practice_field.pdffieldlabel

                # Clean up the field labels - remove braces and split by comma
                pdf_field_labels_clean = pdf_field_labels_raw.replace("{", "").replace(
                    "}", ""
                )
                pdf_labels = [
                    label.strip()
                    for label in pdf_field_labels_clean.split(",")
                    if label.strip()
                ]

                logger.info(
                    f"Processing practice field {practice_field.practicefieldid} with labels: {pdf_labels}"
                )

                # Process each individual PDF field label
                for label in pdf_labels:
                    # Clean up any extra quotes and whitespace
                    label = label.upper().strip().strip("'").strip('"').strip()

                    # Determine the value and field type based on suffix OR use the field value directly
                    mapped_value = None
                    field_type_name = "unknown"

                    if label.endswith(".1"):
                        # .1 = frequency
                        mapped_value = eligibility_values.frequency
                        field_type_name = "frequency"

                    elif label.endswith(".2"):
                        # .2 = coveragepercent
                        mapped_value = (
                            str(eligibility_values.coveragepercent)
                            if eligibility_values.coveragepercent is not None
                            else None
                        )
                        field_type_name = "coveragepercent"

                    elif label.endswith(".3"):
                        # .3 = age_limit
                        mapped_value = eligibility_values.age_limit
                        field_type_name = "age_limit"

                    elif label.endswith(".4"):
                        # .4 = history (date)
                        mapped_value = (
                            str(eligibility_values.history)
                            if eligibility_values.history is not None
                            else None
                        )
                        field_type_name = "history"

                    elif label.endswith(".5"):
                        # .5 = deductable - map met/not met to Yes/No
                        deductable_value = eligibility_values.deductable
                        if deductable_value:
                            deductable_lower = str(deductable_value).lower().strip()
                            if deductable_lower == "met":
                                mapped_value = "Yes"
                            elif deductable_lower == "not met":
                                mapped_value = "No"
                            else:
                                mapped_value = deductable_value
                        else:
                            mapped_value = None
                        field_type_name = "deductable"

                    elif label.endswith(".6"):
                        # .6 = history_text
                        mapped_value = eligibility_values.history_text
                        field_type_name = "history_text"

                    elif label.endswith(".8"):
                        # .8 = additional_data (JSON field) - extract lifetimeMaximum or other data
                        if eligibility_values.additional_data:
                            try:
                                # Parse the JSON string
                                additional_data_dict = json.loads(
                                    eligibility_values.additional_data
                                )
                                # Try to get lifetimeMaximum first, then fall back to the entire dict as string
                                if isinstance(additional_data_dict, dict):
                                    # Check for lifetimeMaximum specifically
                                    if "lifetimeMaximum" in additional_data_dict:
                                        mapped_value = str(
                                            additional_data_dict["lifetimeMaximum"]
                                        )
                                        logger.info(
                                            f"Extracted lifetimeMaximum for .8 suffix: {mapped_value}"
                                        )
                                    else:
                                        # If no lifetimeMaximum, use the first available value or entire dict
                                        if additional_data_dict:
                                            # Get the first value from the dict
                                            first_key = next(iter(additional_data_dict))
                                            mapped_value = str(
                                                additional_data_dict[first_key]
                                            )
                                            logger.info(
                                                f"Using {first_key} value for .8 suffix: {mapped_value}"
                                            )
                                        else:
                                            mapped_value = None
                                            logger.info(
                                                "Empty additional_data dict for .8 suffix"
                                            )
                                else:
                                    # If it's not a dict, use the value as is
                                    mapped_value = str(additional_data_dict)
                                    logger.info(
                                        f"Non-dict additional_data for .8 suffix: {mapped_value}"
                                    )
                            except (json.JSONDecodeError, KeyError, TypeError) as e:
                                logger.warning(
                                    f"Error parsing additional_data for .8 suffix: {e}. "
                                    f"Raw data: {eligibility_values.additional_data}"
                                )
                                # Fall back to using the raw string if parsing fails
                                mapped_value = eligibility_values.additional_data
                        else:
                            mapped_value = None
                            logger.info("No additional_data available for .8 suffix")
                        field_type_name = "additional_data"

                    elif label.endswith(".7"):
                        # .7 = percentage matching with Basic/Preventive/Major values
                        # Get the ADA code from the current verification record
                        if hasattr(eligibility_values, 'adacodeid') and eligibility_values.adacodeid:
                            ada_code_id = eligibility_values.adacodeid
                            
                            # Get the percentage for this ADA code
                            ada_percentage = eligibility_values.coveragepercent
                            
                            if ada_percentage is not None:
                                logger.info(f"Processing .7 suffix for ADA code {ada_code_id} with percentage {ada_percentage}%")
                                
                                # Convert decimal percentage to float for comparison
                                ada_percentage_float = float(ada_percentage)
                                logger.info(f"ADA percentage as float: {ada_percentage_float}")
                                
                                # Query to find matching percentages in Basic/Preventive/Major categories
                                matching_categories = []
                                
                                # Get all eligibility values for this verification that have Basic/Preventive/Major descriptions
                                # Note: Basic/Preventive/Major percentages are stored as text in fieldvalue, not coveragepercent
                                category_query = (
                                    db.session.query(EligibilityVerificationValues, PracticeVerificationField)
                                    .join(
                                        PracticeVerificationField,
                                        EligibilityVerificationValues.practicefieldid == PracticeVerificationField.practicefieldid
                                    )
                                    .filter(
                                        EligibilityVerificationValues.eligibility_verification_insplanid.in_(insplan_id_list),
                                        PracticeVerificationField.practiceid == practice_id,
                                        PracticeVerificationField.tenantid == tenant_id,
                                        PracticeVerificationField.isactive == True,
                                        PracticeVerificationField.practice_field_description.in_(['Basic', 'Preventive', 'Major']),
                                        EligibilityVerificationValues.fieldvalue.isnot(None),
                                        EligibilityVerificationValues.fieldvalue != ""
                                    )
                                )
                                
                                category_results = category_query.all()
                                logger.info(f"Found {len(category_results)} Basic/Preventive/Major records to check")
                                
                                for ev_values, pv_field in category_results:
                                    category_name = pv_field.practice_field_description
                                    category_percentage_text = ev_values.fieldvalue
                                    
                                    logger.info(f"Checking {category_name}: '{category_percentage_text}' vs ADA {ada_percentage_float}")
                                    
                                    # Convert text percentage to float for comparison
                                    try:
                                        # Handle various text formats: "70%", "70", "0.70", etc.
                                        category_percentage_text = str(category_percentage_text).strip()
                                        
                                        if category_percentage_text.endswith('%'):
                                            # Remove % and convert
                                            category_percentage_float = float(category_percentage_text[:-1])
                                        else:
                                            category_percentage_float = float(category_percentage_text)
                                            # If value is between 0 and 1, assume it's decimal (0.70 = 70%)
                                            if 0 < category_percentage_float < 1:
                                                category_percentage_float *= 100
                                        
                                        logger.info(f"{category_name} percentage as float: {category_percentage_float}")
                                        
                                        # Compare with tolerance for floating point precision
                                        if abs(ada_percentage_float - category_percentage_float) < 0.01:
                                            if category_name not in matching_categories:
                                                matching_categories.append(category_name)
                                                logger.info(f"✓ Found matching {category_name} percentage: {category_percentage_float}% matches ADA {ada_percentage_float}%")
                                        else:
                                            logger.info(f"✗ {category_name} percentage {category_percentage_float}% does not match ADA {ada_percentage_float}%")
                                            
                                    except (ValueError, TypeError) as e:
                                        logger.warning(f"Could not convert {category_name} percentage '{category_percentage_text}' to float: {e}")
                                
                                # Create the result string
                                if matching_categories:
                                    # Sort for consistent output: Basic, Preventive, Major
                                    category_order = {'Basic': 1, 'Preventive': 2, 'Major': 3}
                                    matching_categories.sort(key=lambda x: category_order.get(x, 4))
                                    mapped_value = ', '.join(matching_categories)
                                    logger.info(f"Mapped .7 suffix to: '{mapped_value}'")
                                else:
                                    mapped_value = None
                                    logger.info(f"No matching categories found for {ada_percentage}% - will not print anything")
                            else:
                                mapped_value = None
                                logger.info("No percentage available for .7 suffix")
                        else:
                            mapped_value = None
                            logger.info("No ADA code ID available for .7 suffix")
                        
                        field_type_name = "percentage_categories"

                    else:
                        # For normal fields (V1, V5, PMS1, etc.) - use the fieldvalue directly
                        mapped_value = eligibility_values.fieldvalue
                        field_type_name = "direct_field"

                    # Only add to result if we have a valid value
                    if mapped_value is not None and str(mapped_value).strip():
                        # Get the replace type from practice field (default to 'replace')
                        replace_type = (
                            practice_field.replace_type.lower()
                            if practice_field.replace_type
                            else "replace"
                        )

                        field_data[label] = {
                            "value": str(mapped_value).strip(),
                            "field_type": replace_type,
                        }

                        logger.info(
                            f"Field mapping: '{label}' -> '{mapped_value}' (type: {replace_type}, field: {field_type_name})"
                        )
                    else:
                        logger.info(
                            f"Skipping '{label}' - no value available for {field_type_name}"
                        )

            # Step 4: Get question-response data and merge it with field data
            try:
                question_data = self.get_verification_question_data(
                    tenant_id, verification_id, practice_id
                )

                if question_data:
                    logger.info(
                        f"Merging {len(question_data)} question mappings with field data"
                    )
                    # Merge question data into field_data
                    field_data.update(question_data)
                    logger.info(f"Total mappings after merge: {len(field_data)}")
                else:
                    logger.info("No question data to merge")

            except Exception as question_error:
                logger.warning(
                    f"Failed to get question data, continuing with field data only: {question_error}"
                )

            logger.info(
                f"Retrieved {len(field_data)} total mappings (fields + questions) for verification_id: {verification_id}, practice_id: {practice_id}"
            )
            return field_data

        except Exception as e:
            logger.error(f"Error retrieving field data: {str(e)}", exc_info=True)
            raise

    def get_verification_question_data(
        self, tenant_id: int, verification_id: int, practice_id: int
    ) -> dict:
        """
        Get verification question data with PDF field label mapping for question formats like V50_Q1, V47_Q1
        Returns dict like {'V50_Q1': {'value': 'response_text', 'field_type': 'replace'}}
        """
        try:
            logger.info(
                f"Fetching question data for verification_id: {verification_id}, practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            # Step 1: Query practice questions with their responses
            question_query = (
                db.session.query(
                    PracticeVerificationFieldQuestion,
                    EligibilityVerificationQuestionResponse,
                )
                .join(
                    EligibilityVerificationQuestionResponse,
                    PracticeVerificationFieldQuestion.questionid
                    == EligibilityVerificationQuestionResponse.questionid,
                )
                .filter(
                    EligibilityVerificationQuestionResponse.verificationid
                    == verification_id,
                    PracticeVerificationFieldQuestion.tenant_id == tenant_id,
                    PracticeVerificationFieldQuestion.isactive == True,
                    PracticeVerificationFieldQuestion.pdffieldlabel.isnot(None),
                    PracticeVerificationFieldQuestion.pdffieldlabel != "",
                    EligibilityVerificationQuestionResponse.isactive == True,
                )
            )

            rows = question_query.all()

            if not rows:
                logger.info(
                    f"No question data found for verification_id: {verification_id}, practice_id: {practice_id}"
                )
                return {}

            # Step 2: Process the results to extract PDF field labels and map responses
            question_data = {}

            for question, response in rows:
                # Get the PDF field label (e.g., 'V50_Q1', 'V47_Q1')
                pdf_field_label = (
                    question.pdffieldlabel.strip() if question.pdffieldlabel else ""
                )

                # Debug logging for question ID 2
                if question.questionid == 2:
                    logger.info(f"Found question ID 2:")
                    logger.info(f"  PDF Field Label: '{pdf_field_label}'")
                    logger.info(f"  Response Text: '{response.responsetext}'")
                    logger.info(f"  Question Text: '{question.questiontext}'")

                if pdf_field_label and response.responsetext:
                    response_text = str(response.responsetext).strip()

                    if response_text:  # Only add if there's a valid response
                        question_data[pdf_field_label] = {
                            "value": response_text,
                            "field_type": "replace",  # Questions are typically replaced
                            "question_text": question.questiontext or "",
                            "question_id": question.questionid,
                            "response_id": response.responseid,
                        }

                        logger.info(
                            f"Question mapping: '{pdf_field_label}' -> '{response_text}' (Question: {question.questiontext})"
                        )
                    else:
                        logger.info(
                            f"Skipping '{pdf_field_label}' - empty response text"
                        )
                else:
                    logger.info(
                        f"Skipping question {question.questionid} - missing PDF label or response"
                    )

            logger.info(
                f"Retrieved {len(question_data)} question mappings for verification_id: {verification_id}"
            )
            return question_data

        except Exception as e:
            logger.error(f"Error retrieving question data: {str(e)}", exc_info=True)
            raise

    def save_pdf_output(
        self,
        tenant_id: int,
        verification_id: int,
        practice_id: int,
        patient_num: int,
        template_id: int,
        pdf_data: bytes,
        filename: str,
        fields_replaced: int,
        generated_by: int,
    ) -> int:
        """
        Save generated PDF to pdf_output table - ORM version (Updated for actual model)
        Stores the filled PDF along with metadata
        """
        try:
            logger.info(
                f"Saving PDF output for verification_id: {verification_id}, practice_id: {practice_id}"
            )

            # First validate that the verification_id exists in eligibility_verification table
            verification_exists = (
                db.session.query(EligibilityVerification)
                .filter_by(verificationid=verification_id, tenantid=tenant_id)
                .first()
            )

            if not verification_exists:
                raise ValueError(
                    f"Verification ID {verification_id} does not exist for tenant {tenant_id}"
                )

            # Create new PDF output record using ORM - only fields that exist in model
            new_pdf_output = PdfOutput(
                tenantid=tenant_id,
                verificationid=verification_id,
                practiceid=practice_id,
                patient_id=patient_num,
                templateid=template_id,
                pdffile=pdf_data,
                generatedby=generated_by,
                # Note: filename, fieldsreplaced, status, createddate, lastupdateddate are commented out in model
            )

            # Add to session and commit
            db.session.add(new_pdf_output)
            db.session.commit()

            # Get the generated ID
            pdf_id = new_pdf_output.pdfid

            logger.info(
                f"Saved PDF output with ID: {pdf_id} for verification_id: {verification_id}"
            )
            logger.info(
                f"Note: filename '{filename}' and fields_replaced '{fields_replaced}' not stored (columns commented out)"
            )

            return pdf_id

        except Exception as e:
            logger.error(f"Error saving PDF output: {str(e)}", exc_info=True)
            db.session.rollback()
            raise
