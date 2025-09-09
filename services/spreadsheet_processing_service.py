import pandas as pd
import os
from datetime import datetime
from dao.spreadsheet_processing_dao import SpreadsheetProcessingDAO
from config.config_loader import load_config
from services.activity_log_service import ActivityLogService
import logging

logger = logging.getLogger(__name__)


class SpreadsheetProcessingService:
    def __init__(self):
        logger.info("Initializing SpreadsheetProcessingService")
        self.dao = SpreadsheetProcessingDAO()
        self.config = load_config()
        self.activity_log_service = ActivityLogService()
        self.existing_patients = []
        self.skipped_patients = []

        # FIXED: All 8 fields are mandatory as per your requirement
        self.required_fields = [
            "Patient Name",
            "Patient DOB",
            "Subscriber Name",
            "Subscriber DOB",
            "Relationship",
            "ID NUMBER / SSN #",
            "Insurance Name",
            "Insurance Tel#",
        ]

        self.skipped_patients = []
        logger.info("SpreadsheetProcessingService initialized successfully")
        logger.info(f"Required fields (ALL MANDATORY): {self.required_fields}")

    def process_spreadsheet(self, uploaded_file, practice_id, current_user):
        """Main method to process uploaded spreadsheet"""

        try:
            logger.info("=== Starting spreadsheet processing ===")
            logger.info(f"Practice ID: {practice_id}, User: {current_user.username}")
            self.existing_patients = []
            self.skipped_patients = []
            # Save uploaded file
            file_path = self._save_uploaded_file(uploaded_file)
            logger.info(f"File saved successfully: {file_path}")

            # Read and parse Excel file
            patients_data = self._extract_patients_from_excel(file_path)
            logger.info(
                f"Extracted {len(patients_data)} potential patients from spreadsheet"
            )

            # Get practice verification fields
            practice_fields = self._get_practice_fields(practice_id)
            logger.info(f"Retrieved {len(practice_fields)} practice-specific fields")

            # Process each patient
            processed_count = 0
            verification_count = 0
            existing_count = 0
            failed_existing_patients = []  # Track patients that failed due to existing

            for patient_data in patients_data:
                patient_name = patient_data.get("Patient Name", "Unknown")
                logger.info(f"Processing patient: {patient_name}")

                # Validate patient data (ALL 8 fields required)
                if self._validate_patient_data(patient_data):
                    logger.info("Patient validation passed, creating records...")

                    # Create patient and verification records
                    success, was_existing = self._create_patient_verification_records(
                        patient_data, practice_id, practice_fields, current_user
                    )

                    if success:
                        processed_count += 1
                        verification_count += 1
                        logger.info("NEW patient records created successfully")
                    elif was_existing:
                        existing_count += 1
                        failed_existing_patients.append(
                            {
                                "patient_name": patient_name,
                                "reason": "Patient already exists in practice",
                            }
                        )
                        logger.info(
                            f"Patient {patient_name} already existed, verification record wasn't created again."
                        )
                    else:
                        logger.error(
                            f"Failed to create records for patient: {patient_name}"
                        )
                else:
                    logger.warning(
                        f"Patient validation failed - missing required fields, skipping: {patient_name}"
                    )

            # Generate error report if needed
            error_report_file = None
            if self.skipped_patients:
                error_report_file = self._generate_error_report(practice_id)
                logger.info(f"Error report generated: {error_report_file}")

            # Cleanup uploaded file
            self._cleanup_file(file_path)

            logger.info("=== Spreadsheet processing completed ===")
            logger.info(
                f"Total processed: {processed_count}, Verifications created: {verification_count}"
            )
            logger.info(f"Skipped patients: {len(self.skipped_patients)}")
            file_upload_id = None
            # Create file upload record
            try:
                file_upload_id = self.dao.create_file_upload_record(
                    filename=uploaded_file.filename,
                    file_type="Excel",
                    file_location=file_path,  # You have this from _save_uploaded_file
                    practice_id=practice_id,
                    patients_processed=processed_count,
                    patients_skipped=len(self.skipped_patients),
                    created_by=current_user.user_id,
                )
                logger.info(f"File upload record created with ID: {file_upload_id}")
            except Exception as e:
                logger.warning(f"Failed to create file upload record: {str(e)}")
                # Don't fail the whole process if file tracking fails
            logger.info("=== FINAL PROCESSING RESULTS ===")
            logger.info(f"processed_count: {processed_count}")
            logger.info(f"verification_count: {verification_count}")
            logger.info(f"existing_count: {existing_count}")
            logger.info(f"skipped_patients: {len(self.skipped_patients)}")
            logger.info(f"existing_patients list: {self.existing_patients}")
            if existing_count > 0:
                error_message = "Patient with this practice is already present, unable to create verification record"
                if existing_count > 1:
                    error_message = f"{existing_count} patients with this practice are already present, unable to create verification records"
                logger.info(
                    "=== Processing completed with existing patient conflicts ==="
                )
                logger.info(f"Existing patients found: {existing_count}")
                logger.info(f"Failed existing patients: {failed_existing_patients}")

                return {
                    "success": False,
                    "message": error_message,
                    "patients_processed": processed_count,
                    "verifications_created": verification_count,
                    "patients_existing": existing_count,
                    "patients_skipped": len(self.skipped_patients),
                    "existing_patients_details": failed_existing_patients,
                }

            return {
                "success": True,
                "message": f"Successfully processed {processed_count} patients and created {verification_count} verification records",
                "patients_processed": processed_count,
                "verifications_created": verification_count,
                "patients_skipped": len(self.skipped_patients),
                "error_report_file": error_report_file,
                "file_upload_id": file_upload_id,  # Add this
                "patients_existing": existing_count,
            }

        except Exception as e:
            logger.error(f"Error in spreadsheet processing: {str(e)}")
            import traceback

            logger.error(f"Stack trace: {traceback.format_exc()}")
            return {
                "success": False,
                "message": f"Failed to process spreadsheet: {str(e)}",
            }

    def _save_uploaded_file(self, uploaded_file):
        """Save uploaded file to configured directory"""
        try:
            logger.info(f"Saving uploaded file: {uploaded_file.filename}")

            # Get upload directory from config
            upload_dir = self.config["FOLDERS"]["MAIN"]

            # Create directory if it doesn't exist
            os.makedirs(upload_dir, exist_ok=True)

            # Generate unique filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"upload_{timestamp}_{uploaded_file.filename}"
            file_path = os.path.join(upload_dir, filename)

            # Save file
            uploaded_file.save(file_path)
            logger.info(f"File saved successfully to: {file_path}")

            return file_path

        except Exception as e:
            logger.error(f"Error saving uploaded file: {str(e)}")
            raise Exception(f"Failed to save uploaded file: {str(e)}")

    def _normalize_field_names(self, patient_data):
        """Normalize field names to handle variations"""
        normalized_data = {}

        # Field name mapping - maps Excel field names to expected field names
        field_mappings = {
            # Patient Name variations
            "patient name": "Patient Name",
            "patientname": "Patient Name",
            "patient_name": "Patient Name",
            "name": "Patient Name",
            # Patient DOB variations
            "patient dob": "Patient DOB",
            "patientdob": "Patient DOB",
            "patient_dob": "Patient DOB",
            "patient date of birth": "Patient DOB",
            "dob": "Patient DOB",
            "date of birth": "Patient DOB",
            # Subscriber Name variations
            "subscriber name": "Subscriber Name",
            "subscribername": "Subscriber Name",
            "subscriber_name": "Subscriber Name",
            # Subscriber DOB variations
            "subscriber dob": "Subscriber DOB",
            "subscriberdob": "Subscriber DOB",
            "subscriber_dob": "Subscriber DOB",
            "subscriber date of birth": "Subscriber DOB",
            # Relationship variations
            "relationship": "Relationship",
            "relation": "Relationship",
            # ID Number variations
            "id number / ssn #": "ID NUMBER / SSN #",
            "id number": "ID NUMBER / SSN #",
            "ssn": "ID NUMBER / SSN #",
            "id_number": "ID NUMBER / SSN #",
            "social security number": "ID NUMBER / SSN #",
            # Insurance Name variations
            "insurance name": "Insurance Name",
            "insurancename": "Insurance Name",
            "insurance_name": "Insurance Name",
            "carrier": "Insurance Name",
            "insurance carrier": "Insurance Name",
            # Insurance Tel variations
            "insurance tel#": "Insurance Tel#",
            "insurance tel": "Insurance Tel#",
            "insurance phone": "Insurance Tel#",
            "insurance telephone": "Insurance Tel#",
            "tel#": "Insurance Tel#",
            "phone": "Insurance Tel#",
        }

        for original_field, value in patient_data.items():
            # Try to find a mapping for this field
            normalized_field = None

            # First try exact match (case insensitive)
            normalized_key = original_field.lower().strip()
            if normalized_key in field_mappings:
                normalized_field = field_mappings[normalized_key]
            else:
                # Try partial matches
                for mapping_key, standard_field in field_mappings.items():
                    if mapping_key in normalized_key or normalized_key in mapping_key:
                        normalized_field = standard_field
                        break

            # Use normalized field name if found, otherwise use original
            final_field = normalized_field if normalized_field else original_field
            normalized_data[final_field] = value

            # Log the mapping for debugging
            if normalized_field and normalized_field != original_field:
                logger.debug(f"Field mapped: '{original_field}' -> '{final_field}'")

        return normalized_data

    def _extract_patients_from_excel(self, file_path):
        """Enhanced method to handle both single and multi-insurance Excel formats"""
        try:
            logger.info(f"Reading Excel file: {file_path}")

            # Read Excel file
            df = pd.read_excel(file_path, header=None)
            logger.info(f"Excel loaded with shape: {df.shape}")

            # Analyze column structure to detect single vs multi-insurance format
            column_analysis = self._analyze_excel_column_structure(df)

            # Extract patient data based on analysis
            all_patients_data = []

            # Process multi-insurance groups (PRIMARY/SECONDARY pairs)
            for group in column_analysis["multi_insurance_groups"]:
                primary_data = self._extract_patient_data_from_column(
                    df, group["primary_col"]
                )
                secondary_data = self._extract_patient_data_from_column(
                    df, group["secondary_col"]
                )

                if primary_data:
                    all_patients_data.append(primary_data)
                    logger.info(
                        f"Extracted PRIMARY insurance data for: {primary_data.get('Patient Name', 'Unknown')}"
                    )

                if secondary_data:
                    all_patients_data.append(secondary_data)
                    logger.info(
                        f"Extracted SECONDARY insurance data for: {secondary_data.get('Patient Name', 'Unknown')}"
                    )

            # Process single insurance columns
            for col_info in column_analysis["single_insurance_columns"]:
                patient_data = self._extract_patient_data_from_column(
                    df, col_info["column"]
                )
                if patient_data:
                    all_patients_data.append(patient_data)
                    logger.info(
                        f"Extracted single insurance data for: {patient_data.get('Patient Name', 'Unknown')}"
                    )

            logger.info(
                f"Total patient data records extracted: {len(all_patients_data)}"
            )
            return all_patients_data

        except Exception as e:
            logger.error(f"Error reading Excel file: {str(e)}")
            raise Exception(f"Failed to read Excel file: {str(e)}")

    def _analyze_excel_column_structure(self, df):
        """Analyze Excel columns to identify single vs multi-insurance patterns"""
        try:
            logger.info("Analyzing Excel column structure...")

            # Skip column 0 (field names) and analyze data columns
            data_columns = list(range(1, len(df.columns)))

            # Look for PRIMARY/SECONDARY headers in the Excel
            headers = {}
            for col_idx in data_columns:
                # Check multiple rows for headers
                for row_idx in range(min(10, len(df))):
                    cell_value = str(df.iloc[row_idx, col_idx]).strip().upper()
                    if "PRIMARY" in cell_value or "SECONDARY" in cell_value:
                        headers[col_idx] = cell_value
                        break

            multi_insurance_groups = []
            single_insurance_columns = []
            processed_columns = set()

            # Look for PRIMARY/SECONDARY pairs
            primary_cols = [
                col for col, header in headers.items() if "PRIMARY" in header
            ]
            secondary_cols = [
                col for col, header in headers.items() if "SECONDARY" in header
            ]

            # Match PRIMARY with SECONDARY columns
            for primary_col in primary_cols:
                corresponding_secondary = None
                for secondary_col in secondary_cols:
                    if abs(secondary_col - primary_col) <= 2:  # Within 2 columns
                        corresponding_secondary = secondary_col
                        break

                if corresponding_secondary:
                    multi_insurance_groups.append(
                        {
                            "primary_col": primary_col,
                            "secondary_col": corresponding_secondary,
                        }
                    )
                    processed_columns.add(primary_col)
                    processed_columns.add(corresponding_secondary)
                    logger.info(
                        f"Found multi-insurance pair: Column {primary_col} (PRIMARY) & Column {corresponding_secondary} (SECONDARY)"
                    )

            # Identify single insurance columns (columns with patient data that aren't part of multi-insurance groups)
            for col_idx in data_columns:
                if col_idx not in processed_columns:
                    if self._column_contains_patient_data(df, col_idx):
                        single_insurance_columns.append(
                            {"column": col_idx, "type": "single_insurance"}
                        )
                        logger.info(f"Found single insurance column: Column {col_idx}")

            result = {
                "multi_insurance_groups": multi_insurance_groups,
                "single_insurance_columns": single_insurance_columns,
            }

            logger.info(
                f"Column analysis complete: {len(multi_insurance_groups)} multi-insurance groups, {len(single_insurance_columns)} single insurance columns"
            )
            return result

        except Exception as e:
            logger.error(f"Error analyzing column structure: {str(e)}")
            # Fallback to single insurance processing for data columns only
            return {
                "multi_insurance_groups": [],
                "single_insurance_columns": [
                    {"column": i, "type": "single_insurance"}
                    for i in range(1, len(df.columns))
                ],
            }

    def _column_contains_patient_data(self, df, col_idx):
        """Check if a column contains patient data by looking for actual patient information"""
        try:
            if (
                col_idx >= len(df.columns) or col_idx == 0
            ):  # Skip column 0 as it contains field names
                return False

            column_data = df.iloc[:, col_idx].fillna("").astype(str)
            field_names_column = df.iloc[:, 0].fillna("").astype(str)

            # Find rows with key field names
            patient_name_row = None
            insurance_name_row = None

            for row_idx, field_name in enumerate(field_names_column):
                field_name_clean = field_name.strip()
                if field_name_clean == "Patient Name":
                    patient_name_row = row_idx
                elif field_name_clean == "Insurance Name":
                    insurance_name_row = row_idx

            # Check if this column has data for both patient name and insurance name
            has_patient_name = (
                patient_name_row is not None
                and patient_name_row < len(column_data)
                and column_data.iloc[patient_name_row].strip()
                and column_data.iloc[patient_name_row].strip()
                not in ["Patient Name", "nan"]
            )

            has_insurance_name = (
                insurance_name_row is not None
                and insurance_name_row < len(column_data)
                and column_data.iloc[insurance_name_row].strip()
                and column_data.iloc[insurance_name_row].strip()
                not in ["Insurance Name", "nan"]
            )

            result = has_patient_name and has_insurance_name
            if result:
                logger.debug(
                    f"Column {col_idx} contains patient data: Patient={column_data.iloc[patient_name_row] if patient_name_row else 'N/A'}, Insurance={column_data.iloc[insurance_name_row] if insurance_name_row else 'N/A'}"
                )

            return result

        except Exception as e:
            logger.error(f"Error checking column data: {str(e)}")
            return False

    def _extract_patient_data_from_column(self, df, col_idx):
        """Extract patient data from a specific column using field name mapping"""
        try:
            if col_idx >= len(df.columns):
                return None

            column_data = df.iloc[:, col_idx].fillna("")
            field_names_column = df.iloc[:, 0].fillna(
                ""
            )  # Assuming field names are in column A

            # Create field mapping based on actual field names in the Excel
            field_mapping = {}
            for row_idx, field_name in enumerate(field_names_column):
                field_name_str = str(field_name).strip()
                if field_name_str in [
                    "Patient Name",
                    "Patient DOB",
                    "Subscriber Name",
                    "Subscriber DOB",
                    "Relationship",
                    "ID NUMBER / SSN #",
                    "Insurance Name",
                    "Insurance Tel#",
                ]:
                    field_mapping[field_name_str] = row_idx

            if not field_mapping:
                logger.debug(f"No field mappings found in column {col_idx}")
                return None

            # Extract data based on field mapping
            patient_data = {}
            for field_name, row_idx in field_mapping.items():
                if row_idx < len(df):
                    value = str(column_data.iloc[row_idx]).strip()
                    if value and value.lower() not in ["", "nan", "none"]:
                        patient_data[field_name] = value

            # Validate that we have required fields
            required_fields = ["Patient Name", "Patient DOB", "Insurance Name"]
            if all(
                field in patient_data and patient_data[field]
                for field in required_fields
            ):
                logger.debug(
                    f"Extracted patient data from column {col_idx}: {patient_data.get('Patient Name')} - {patient_data.get('Insurance Name')}"
                )
                return patient_data
            else:
                logger.debug(
                    f"Column {col_idx} does not contain complete patient data. Found fields: {list(patient_data.keys())}"
                )
                return None

        except Exception as e:
            logger.error(
                f"Error extracting patient data from column {col_idx}: {str(e)}"
            )
            return None

    def _get_practice_fields(self, practice_id):
        """Get practice-specific verification fields"""
        try:
            logger.info(f"Retrieving practice fields for practice ID: {practice_id}")
            practice_fields = self.dao.get_practice_verification_fields(practice_id)
            logger.info(f"Retrieved {len(practice_fields)} practice fields")
            return practice_fields
        except Exception as e:
            logger.error(f"Error getting practice fields: {str(e)}")
            raise Exception(f"Failed to retrieve practice fields: {str(e)}")

    def _validate_patient_data(self, patient_data):
        """Validate that patient has ALL 8 required fields including ID Number"""
        try:
            patient_name = patient_data.get("Patient Name", "Unknown")
            logger.info(f"Validating patient data for: {patient_name}")

            missing_fields = []

            # Check ALL 8 required fields
            for field in self.required_fields:
                value = patient_data.get(field)
                if (
                    not value
                    or str(value).strip() == ""
                    or str(value).lower() == "texted"
                ):
                    missing_fields.append(field)

            # Additional validation for ID Number (must be alphanumeric)
            id_number = patient_data.get("ID NUMBER / SSN #")
            if id_number:
                # Remove spaces and check if it has content
                normalized_id = str(id_number).replace(" ", "").strip()
                if not normalized_id:
                    if "ID NUMBER / SSN #" not in missing_fields:
                        missing_fields.append("ID NUMBER / SSN #")

            if missing_fields:
                logger.warning(
                    f"Patient {patient_name} missing required fields: {missing_fields}"
                )

                # Add to skipped patients list
                self.skipped_patients.append(
                    {
                        "patient_name": patient_name,
                        "patient_dob": patient_data.get("Patient DOB"),
                        "id_number": patient_data.get("ID NUMBER / SSN #"),
                        "missing_fields": missing_fields,
                        "reason": "Missing required fields - all 8 fields are mandatory",
                        "available_data": {
                            k: v
                            for k, v in patient_data.items()
                            if v and str(v).strip() != "" and str(v).lower() != "texted"
                        },
                    }
                )

                return False

            logger.info(
                f"Patient {patient_name} validation passed - all 8 required fields present"
            )
            return True

        except Exception as e:
            logger.error(f"Error validating patient data: {str(e)}")
            return False

    def _get_or_create_patient(self, patient_data, current_user, practice_id=None):
        """UPDATED: Your existing method with practice_id parameter and relationship creation"""
        try:
            # Parse patient data
            name_parts = self._parse_patient_name(patient_data["Patient Name"])
            patient_dob = self._parse_date(patient_data["Patient DOB"])
            id_number = patient_data.get("ID NUMBER / SSN #", "").strip()
            subscriber_name = patient_data.get("Subscriber Name")
            subscriber_dob = self._parse_date(patient_data.get("Subscriber DOB"))
            relationship = patient_data.get("Relationship")
            insurance_name = patient_data.get("Insurance Name")
            insurance_tel = patient_data.get("Insurance Tel#")
            if not patient_dob:
                logger.error(
                    f"Could not parse DOB for patient {patient_data['Patient Name']}"
                )
                return None

            # Check for duplicate patient (your existing logic)
            existing_patient_id = self.dao.check_duplicate_patient(
                fname=name_parts["fname"],
                lname=name_parts["lname"],
                birthdate=patient_dob,
                idnumber=id_number,
                tenant_id=current_user.tenant_id,
            )

            if existing_patient_id:
                logger.info(
                    f"EXISTING PATIENT FOUND: Using patient ID {existing_patient_id}"
                )
                patient_name = patient_data.get("Patient Name", "Unknown")
                self.existing_patients.append(
                    {"patient_name": patient_name, "patient_id": existing_patient_id}
                )
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action=f"Existing patient found from spreadsheet ID: {existing_patient_id}",
                        status="SUCCESS",
                        activity_type_id=35,  # SPR012 - Eligibility verification values created from spreadsheet
                        comments=f"Existing patient found from spreadsheet ID: {existing_patient_id}",
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to log verification values creation: {str(e)}"
                    )
                patient_id = existing_patient_id
                return existing_patient_id, True
            else:
                logger.info(
                    f"NEW PATIENT: Creating record for {name_parts['fname']} {name_parts['lname']}"
                )
                # Create new patient record (your existing logic)
                patient_id = self.dao.create_patient(
                    tenant_id=current_user.tenant_id,
                    fname=name_parts["fname"],
                    lname=name_parts["lname"],
                    middle_i=name_parts["middle_i"],
                    birthdate=patient_dob,
                    idnumber=id_number,
                    subscriber_name=subscriber_name,  #  Move this up
                    subscriber_dob=subscriber_dob,  #  Move this up
                    relationship=relationship,  #  Move this up
                    insurance_name=insurance_name,  #  Move this up
                    insurance_tel=insurance_tel,  #  Move this up
                    created_by=current_user.user_id,  #  Move this down
                    last_modified_by=current_user.user_id,  #  Move this down
                )
                logger.info(f"NEW PATIENT CREATED: Patient ID {patient_id}")
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action=f"New patient Created from spreadsheet ID: {patient_id}",
                        status="SUCCESS",
                        activity_type_id=34,  # SPR012 - Eligibility verification values created from spreadsheet
                        comments=f"New Patient created from spreadsheet ID: {patient_id}",
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to log verification values creation: {str(e)}"
                    )
            # NEW: Create patient_practice relationship if practice_id is provided
            if practice_id and patient_id:
                try:
                    patient_practice_id = self.dao.create_patient_practice_relationship(
                        patient_id=patient_id,
                        practice_id=practice_id,
                        created_by=current_user.user_id,
                        last_modified_by=current_user.user_id,
                    )
                    logger.info(
                        f" Patient {patient_id} linked to practice {practice_id} via patient_practice ID: {patient_practice_id}"
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to create patient_practice relationship: {str(e)}"
                    )
                    # Don't fail the whole process if this fails
            # NEW: Create patient_insurance_provider relationship
            if patient_id and insurance_name:
                try:
                    patient_insurance_provider_id = (
                        self.dao.create_patient_insurance_provider_relationship(
                            patient_id=patient_id,
                            practice_id=practice_id,
                            tenant_id=current_user.tenant_id,
                            insurance_name=insurance_name,
                            insurance_tel=insurance_tel,
                            created_by=current_user.user_id,
                            last_modified_by=current_user.user_id,
                            current_user=current_user,
                        )
                    )
                    logger.info(
                        f" Patient {patient_id} insurance provider relationship created with ID: {patient_insurance_provider_id}"
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to create patient_insurance_provider relationship: {str(e)}"
                    )
                    # Don't fail the whole process if this fails

            return patient_id

        except Exception as e:
            logger.error(f"Error in _get_or_create_patient: {str(e)}")
            return None

    def _create_patient_verification_records(
        self, patient_data, practice_id, practice_fields, current_user
    ):
        """Create all database records for a patient with clean network status integration"""
        try:
            patient_name = patient_data.get("Patient Name", "Unknown")
            insurance_name = patient_data.get("Insurance Name", "Unknown")
            logger.info(
                f"Creating database records for patient: {patient_name} with insurance: {insurance_name}"
            )

            # Get or create patient (existing logic unchanged)
            patient_id, was_existing, bypass_status_check = (
                self._get_or_create_patient_by_name_dob(
                    patient_data, current_user, practice_id
                )
            )

            if not patient_id:
                logger.error(
                    f"Failed to get or create patient record for {patient_name}"
                )
                return False, False

            if was_existing:
                logger.warning(
                    f"Patient {patient_name} already exists in practice {practice_id}, skipping verification creation"
                )
                return False, True

            # Parse patient data for verification record (existing logic unchanged)
            name_parts = self._parse_patient_name(patient_data["Patient Name"])
            patient_dob = self._parse_date(patient_data["Patient DOB"])

            logger.info(f"Using patient ID: {patient_id} for verification records")

            # Create patient_insplans record (existing logic unchanged)
            patient_insplan_id = self.dao.create_patient_insplans_relationship(
                patient_id=patient_id,
                insplan=None,
                tenant_id=current_user.tenant_id,
                created_by=current_user.user_id,
                last_modified_by=current_user.user_id,
                current_user=current_user,
            )
            logger.info(
                f"Patient insplans record created with ID: {patient_insplan_id}"
            )

            # Create patient_insurance_provider relationship (existing logic unchanged)
            if insurance_name and insurance_name != "Unknown":
                try:
                    insurance_tel = patient_data.get("Insurance Tel#", "")
                    patient_insurance_provider_id = (
                        self.dao.create_patient_insurance_provider_relationship(
                            patient_id=patient_id,
                            practice_id=practice_id,
                            tenant_id=current_user.tenant_id,
                            insurance_name=insurance_name,
                            insurance_tel=insurance_tel,
                            created_by=current_user.user_id,
                            last_modified_by=current_user.user_id,
                            current_user=current_user,
                        )
                    )

                    if patient_insurance_provider_id:
                        logger.info(
                            f"Patient insurance provider relationship created with ID: {patient_insurance_provider_id}"
                        )

                except Exception as e:
                    logger.warning(
                        f"Could not create patient_insurance_provider relationship: {str(e)}"
                    )

            # Create insurance_verification record (existing logic unchanged)
            verification_id = self.dao.create_insurance_verification(
                tenant_id=current_user.tenant_id,
                patient_id=patient_id,
                practice_id=practice_id,
                summary_first_name=name_parts["fname"],
                summary_last_name=name_parts["lname"],
                summary_dob=patient_dob,
                summary_carrier=insurance_name,
                created_by=current_user.user_id,
                last_modified_by=current_user.user_id,
                current_user=current_user,
                bypass_status_check=bypass_status_check,
            )

            if verification_id is None:
                logger.info(
                    f"EV creation skipped for patient {patient_id} with insurance {insurance_name}"
                )
                return True, was_existing

            logger.info(
                f"Insurance verification record created with ID: {verification_id}"
            )

            # Activity logging for verification creation (existing logic unchanged)
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Eligibility verification created from spreadsheet: {patient_name}",
                    status="SUCCESS",
                    activity_type_id=42,
                    comments=f"Verification ID: {verification_id}, Patient ID: {patient_id}",
                )
            except Exception as e:
                logger.error(f"Failed to log verification creation: {str(e)}")

            # Create insurance_verification_insplan record (existing logic unchanged)
            iv_insplan_id = self.dao.create_insurance_verification_insplan(
                tenant_id=current_user.tenant_id,
                verification_id=verification_id,
                plan_num=None,
                created_by=current_user.user_id,
                last_modified_by=current_user.user_id,
            )
            logger.info(
                f"Insurance verification insplan record created with ID: {iv_insplan_id}"
            )

            # Activity logging for insplan creation (existing logic unchanged)
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Eligibility verification insplan created from spreadsheet: {patient_name}",
                    status="SUCCESS",
                    activity_type_id=43,
                    comments=f"IV Insplan ID: {iv_insplan_id}, Verification ID: {verification_id}",
                )
            except Exception as e:
                logger.error(f"Failed to log insplan creation: {str(e)}")

            # ✅ CLEAN: Create verification values WITH network status (only change)
            values_created, network_status = (
                self.dao.create_insurance_verification_values_with_network_status(
                    tenant_id=current_user.tenant_id,
                    iv_insplan_id=iv_insplan_id,
                    practice_fields=practice_fields,
                    patient_data=patient_data,
                    created_by=current_user.user_id,
                    last_modified_by=current_user.user_id,
                    practice_id=practice_id,
                    insurance_name=insurance_name,
                )
            )

            logger.info(
                f"Created {values_created} verification values with network status: {network_status}"
            )

            # Enhanced activity logging with network status (existing logic with network status added)
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Eligibility verification values created from spreadsheet: {patient_name}",
                    status="SUCCESS",
                    activity_type_id=44,
                    comments=f"Values: {values_created}, IV Insplan: {iv_insplan_id}, Network: {network_status}",
                )
            except Exception as e:
                logger.error(f"Failed to log verification values creation: {str(e)}")

            logger.info(
                f"All records created successfully for patient: {patient_name}, "
                f"insurance: {insurance_name}, network status: {network_status}"
            )
            return True, False

        except Exception as e:
            logger.error(f"Error creating patient verification records: {str(e)}")
            import traceback

            logger.error(f"Stack trace: {traceback.format_exc()}")
            return False, False

    def _get_or_create_patient_by_name_dob(
        self, patient_data, current_user, practice_id=None
    ):
        """Create or find patient based on Patient Name + Patient DOB (not ID number)"""
        try:
            # Parse patient data
            name_parts = self._parse_patient_name(patient_data["Patient Name"])
            patient_dob = self._parse_date(patient_data["Patient DOB"])

            # Get insurance and subscriber info
            insurance_name = patient_data.get("Insurance Name", "")
            insurance_tel = patient_data.get("Insurance Tel#", "")
            subscriber_name = patient_data.get(
                "Subscriber Name", patient_data["Patient Name"]
            )
            subscriber_dob = self._parse_date(
                patient_data.get("Subscriber DOB", patient_data.get("Patient DOB"))
            )
            relationship = patient_data.get("Relationship", "SELF")
            id_number = patient_data.get("ID NUMBER / SSN #", "")

            logger.info(
                f"Looking for patient: {name_parts['fname']} {name_parts['lname']}, DOB: {patient_dob}"
            )

            # Check for existing patient using Name + DOB
            existing_patient_id = self.dao.find_patient_by_name_dob(
                tenant_id=current_user.tenant_id,
                fname=name_parts["fname"],
                lname=name_parts["lname"],
                birthdate=patient_dob,
            )

            if existing_patient_id:
                logger.info(f"Found existing patient with ID: {existing_patient_id}")

                # NEW REQUIREMENT: Check if existing patient has closed verification status
                # that would allow new verification creation
                can_create_verification = (
                    self.dao.check_patient_verification_status_allows_new_verification(
                        patient_id=existing_patient_id,
                        tenant_id=current_user.tenant_id,
                        practice_id=practice_id,
                        insurance_name=insurance_name,
                    )
                )

                if can_create_verification:
                    logger.info(
                        f"Existing patient {existing_patient_id} has closed verification status - allowing new verification creation"
                    )

                    try:
                        self.activity_log_service.log_user_activity(
                            user_id=current_user.user_id,
                            user_name=current_user.username,
                            action=f"Existing patient with closed verification found from spreadsheet ID: {existing_patient_id}",
                            status="SUCCESS",
                            activity_type_id=35,
                            comments="Patient has closed verification - allowing new verification creation",
                        )
                    except Exception as e:
                        logger.error(f"Failed to log activity: {str(e)}")

                    # Create patient_practice relationship if needed
                    if practice_id:
                        try:
                            self.dao.create_patient_practice_relationship(
                                patient_id=existing_patient_id,
                                practice_id=practice_id,
                                created_by=current_user.user_id,
                                last_modified_by=current_user.user_id,
                                current_user=current_user,
                            )

                            logger.info(
                                f"Patient {existing_patient_id} linked to practice {practice_id}"
                            )
                        except Exception as e:
                            logger.error(
                                f"Failed to create patient_practice relationship: {str(e)}"
                            )

                    # Return existing patient ID, False for was_existing, True for bypass_status_check
                    return existing_patient_id, False, True
                else:
                    logger.info(
                        f"Existing patient {existing_patient_id} has active verification status - blocking new verification creation"
                    )

                    try:
                        self.existing_patients.append(
                            {"patient_id": existing_patient_id}
                        )
                        self.activity_log_service.log_user_activity(
                            user_id=current_user.user_id,
                            user_name=current_user.username,
                            action=f"Existing patient found from spreadsheet ID: {existing_patient_id}",
                            status="SUCCESS",
                            activity_type_id=35,
                            comments="Patient has active verification - blocking new verification creation",
                        )
                    except Exception as e:
                        logger.error(
                            f"Failed to log verification values creation: {str(e)}"
                        )

                    # Create patient_practice relationship if needed
                    if practice_id:
                        try:
                            self.dao.create_patient_practice_relationship(
                                patient_id=existing_patient_id,
                                practice_id=practice_id,
                                created_by=current_user.user_id,
                                last_modified_by=current_user.user_id,
                                current_user=current_user,
                            )

                            logger.info(
                                f"Patient {existing_patient_id} linked to practice {practice_id}"
                            )
                        except Exception as e:
                            logger.error(
                                f"Failed to create patient_practice relationship: {str(e)}"
                            )

                    return existing_patient_id, True, False
            else:
                logger.info(
                    f"No existing patient found, creating new patient: {name_parts['fname']} {name_parts['lname']}"
                )

                # Create new patient record
                patient_id = self.dao.create_patient(
                    tenant_id=current_user.tenant_id,
                    fname=name_parts["fname"],
                    lname=name_parts["lname"],
                    middle_i=name_parts["middle_i"],
                    birthdate=patient_dob,
                    idnumber=id_number,
                    subscriber_name=subscriber_name,
                    subscriber_dob=subscriber_dob,
                    relationship=relationship,
                    insurance_name=insurance_name,
                    insurance_tel=insurance_tel,
                    created_by=current_user.user_id,
                    last_modified_by=current_user.user_id,
                )
                logger.info(f"NEW PATIENT CREATED: Patient ID {patient_id}")
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action=f"New patient Created from spreadsheet ID: {patient_id}",
                        status="SUCCESS",
                        activity_type_id=34,  # SPR012 - Eligibility verification values created from spreadsheet
                        comments=f"New Patient created from spreadsheet ID: {patient_id}",
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to log verification values creation: {str(e)}"
                    )
                # Create patient_practice relationship if needed
                if practice_id:
                    try:
                        self.dao.create_patient_practice_relationship(
                            patient_id=patient_id,
                            practice_id=practice_id,
                            created_by=current_user.user_id,
                            last_modified_by=current_user.user_id,
                            current_user=current_user,
                        )

                        logger.info(
                            f"Patient {patient_id} linked to practice {practice_id}"
                        )
                    except Exception as e:
                        logger.error(
                            f"Failed to create patient_practice relationship: {str(e)}"
                        )

                return patient_id, False, False

        except Exception as e:
            logger.error(f"Error in _get_or_create_patient_by_name_dob: {str(e)}")
            return None, False, False

    def _parse_patient_name(self, full_name):
        """Parse patient name into first, last, and middle initial"""
        try:
            logger.info(f"Parsing patient name: {full_name}")

            if not full_name:
                return {"fname": None, "lname": None, "middle_i": None}

            name_parts = full_name.strip().split()

            if len(name_parts) == 1:
                result = {"fname": name_parts[0], "lname": None, "middle_i": None}
            elif len(name_parts) == 2:
                result = {
                    "fname": name_parts[0],
                    "lname": name_parts[1],
                    "middle_i": None,
                }
            elif len(name_parts) == 3:
                result = {
                    "fname": name_parts[0],
                    "lname": name_parts[2],
                    "middle_i": name_parts[1],
                }
            else:
                middle_parts = " ".join(name_parts[1:-1])
                result = {
                    "fname": name_parts[0],
                    "lname": name_parts[-1],
                    "middle_i": middle_parts[:10],
                }  # Limit to 10 chars

            logger.info(f"Name parsing result: {result}")
            return result

        except Exception as e:
            logger.error(f"Error parsing patient name: {str(e)}")
            return {"fname": full_name, "lname": None, "middle_i": None}

    def _parse_date(self, date_value):
        """Parse date string or datetime object in various formats"""
        try:
            logger.info(f"Parsing date: {date_value} (type: {type(date_value)})")

            if not date_value or str(date_value).lower() == "texted":
                return None

            # Handle pandas datetime objects directly
            if hasattr(date_value, "date"):
                # This is a pandas datetime object
                parsed_date = date_value.date()
                logger.info(f"Date parsed from datetime object: {parsed_date}")
                return parsed_date

            # Handle datetime.datetime objects
            if isinstance(date_value, datetime):
                parsed_date = date_value.date()
                logger.info(f"Date parsed from datetime.datetime: {parsed_date}")
                return parsed_date

            # Handle date objects directly
            if (
                hasattr(date_value, "year")
                and hasattr(date_value, "month")
                and hasattr(date_value, "day")
            ):
                # This is already a date object
                logger.info(f"Date object passed directly: {date_value}")
                return date_value

            # Convert to string and try string parsing
            date_str = str(date_value).strip()

            # Handle datetime strings with time component
            if " " in date_str:
                # Split off the time component
                date_str = date_str.split(" ")[0]
                logger.info(f"Removed time component, using date part: {date_str}")

            # Try different date formats
            formats = [
                "%Y-%m-%d",
                "%m/%d/%Y",
                "%d/%m/%Y",
                "%Y/%m/%d",
                "%d-%m-%Y",
                "%m-%d-%Y",
            ]
            for fmt in formats:
                try:
                    parsed_date = datetime.strptime(date_str, fmt).date()
                    logger.info(f"Date parsed with format {fmt}: {parsed_date}")
                    return parsed_date
                except ValueError:
                    continue

            logger.warning(f"Could not parse date: {date_value}")
            return None

        except Exception as e:
            logger.error(f"Error parsing date: {str(e)}")
            return None

    def _generate_error_report(self, practice_id):
        """Generate error report for skipped patients"""
        try:
            logger.info(
                f"Generating error report for {len(self.skipped_patients)} skipped patients"
            )

            upload_dir = self.config["FOLDERS"]["MISSING_PATIENTS"]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"skipped_patients_practice_{practice_id}_{timestamp}.txt"
            file_path = os.path.join(upload_dir, filename)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write("PATIENTS SKIPPED - MISSING REQUIRED FIELDS\n")
                f.write("=" * 60 + "\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Practice ID: {practice_id}\n")
                f.write("ALL 8 FIELDS ARE MANDATORY:\n")
                for i, field in enumerate(self.required_fields, 1):
                    f.write(f"  {i}. {field}\n")
                f.write("\n")

                for i, patient in enumerate(self.skipped_patients, 1):
                    f.write(f"{i}. Patient Name: {patient['patient_name']}\n")
                    f.write(f"   Patient DOB: {patient['patient_dob']}\n")
                    f.write(f"   Reason: {patient['reason']}\n")
                    f.write(
                        f"   Missing Fields: {', '.join(patient['missing_fields'])}\n"
                    )
                    f.write(
                        f"   Available Data: {len(patient['available_data'])} fields\n"
                    )

                    if patient["available_data"]:
                        f.write("   Available Fields:\n")
                        for field, value in patient["available_data"].items():
                            f.write(f"     - {field}: {value}\n")

                    f.write("\n")

                f.write("SUMMARY:\n")
                f.write(f"Total skipped patients: {len(self.skipped_patients)}\n")
                f.write("Reason: Missing one or more of the 8 required fields\n")

            logger.info(f"Error report generated successfully: {filename}")
            return filename

        except Exception as e:
            logger.error(f"Error generating error report: {str(e)}")
            return None

    def _cleanup_file(self, file_path):
        """Clean up uploaded file"""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"Uploaded file cleaned up: {file_path}")
        except Exception as e:
            logger.warning(f"Could not clean up file {file_path}: {str(e)}")
