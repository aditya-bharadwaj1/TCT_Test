from datetime import datetime
from config.config_loader import load_config
import logging

# Import existing ORM models
from models.user import db
from models.patient_insplans import PatientInsPlans
from models.practice import Practice
from models.practice_verification_field import PracticeVerificationField
from models.verification_field import VerificationField
from models.insurance_provider import InsuranceProvider
from models.eligibility_verification import EligibilityVerification
from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
from models.eligibility_verification_values import EligibilityVerificationValues
from models.patient import Patient
from models.fileupload import FileUpload

# Add this import at the top of spreadsheet_processing_dao.py
from models.eligibility_verification_assignmentrules import (
    EligibilityVerificationAssignmentRules,
)
from models.employee import Employee  # You'll need this for employee status check
from models.patient_practice import PatientPractice
from models.patient_insurance_provider import PatientInsuranceProvider
from models.ada_code_master import AdaCodeMaster
from sqlalchemy import and_, func
from services.activity_log_service import ActivityLogService

logger = logging.getLogger(__name__)


class SpreadsheetProcessingDAO:
    def __init__(self):
        logger.info("Initializing SpreadsheetProcessingDAO with ORM models")
        logger.info("Initializing SpreadsheetProcessingDAO with ORM models")
        self.config = load_config()
        self.activity_log_service = ActivityLogService()
        logger.info("SpreadsheetProcessingDAO initialized")

    def get_practice_verification_fields(self, practice_id):
        """Get all verification fields for a specific practice with field type info"""
        try:
            logger.info(
                f"Fetching practice verification fields for practice ID: {practice_id}"
            )

            practice_fields = (
                db.session.query(
                    PracticeVerificationField.practicefieldid,
                    PracticeVerificationField.fieldid,
                    PracticeVerificationField.adacodeid,
                    VerificationField.fieldname,
                    VerificationField.fieldsection,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practice_id,
                    PracticeVerificationField.isactive,
                )
                .order_by(VerificationField.displayorder, VerificationField.fieldname)
                .all()
            )

            result = []
            for row in practice_fields:
                result.append(
                    {
                        "practicefieldid": row.practicefieldid,
                        "fieldid": row.fieldid,
                        "fieldname": row.fieldname,
                        "adacodeid": row.adacodeid,
                        "fieldsection ": row.fieldsection
                        or "",  # Handle null fieldsection
                    }
                )

            logger.info(f"Retrieved {len(result)} practice verification fields")
            return result

        except Exception as e:
            logger.error(f"Error fetching practice verification fields: {str(e)}")
            raise Exception(f"Failed to fetch practice fields: {str(e)}")

    def create_insurance_verification_values_with_network_status(
        self,
        tenant_id,
        iv_insplan_id,
        practice_fields,
        patient_data,
        created_by,
        last_modified_by,
        practice_id,
        insurance_name,
    ):
        """Create verification values with network status for fieldsection  = 'network_status' fields only"""
        try:
            logger.info(
                f"Creating verification values with network status for practice {practice_id}"
            )

            # Determine network status once
            network_status = self._get_network_status(
                practice_id, insurance_name, tenant_id
            )
            logger.info(f"Determined network status: {network_status}")

            # Create enhanced patient data
            enhanced_patient_data = patient_data.copy()

            # Update only network_status field type fields
            network_fields_updated = 0
            for field in practice_fields:
                fieldsection = field.get("fieldsection ", "").lower()
                if fieldsection == "network_status":
                    field_name = field["fieldname"]
                    enhanced_patient_data[field_name] = network_status
                    network_fields_updated += 1
                    logger.info(
                        f"Updated network status field '{field_name}' to '{network_status}'"
                    )

            if network_fields_updated == 0:
                logger.info("No network status fields found in practice configuration")
            else:
                logger.info(f"Updated {network_fields_updated} network status fields")

            # Get ADA code descriptions
            ada_code_ids = [
                field.get("adacodeid")
                for field in practice_fields
                if field.get("adacodeid")
            ]
            ada_descriptions = {}
            if ada_code_ids:
                ada_codes = AdaCodeMaster.query.filter(
                    AdaCodeMaster.adacodeid.in_(ada_code_ids),
                    AdaCodeMaster.isactive,
                ).all()
                ada_descriptions = {ada.adacodeid: ada.description for ada in ada_codes}

            # Create verification value records
            new_values = []
            current_time = datetime.now()

            for field in practice_fields:
                practicefield_id = field["practicefieldid"]
                field_name = field["fieldname"]
                ada_code_id = field.get("adacodeid")
                fieldsection = field.get("fieldsection ", "")

                # Determine field value
                if ada_code_id and ada_code_id in ada_descriptions:
                    # ADA field - use ADA description
                    final_field_value = ada_descriptions[ada_code_id]
                    logger.debug(f"ADA field '{field_name}' -> '{final_field_value}'")
                else:
                    # Regular field - use enhanced patient data (includes network status)
                    final_field_value = enhanced_patient_data.get(field_name)
                    if fieldsection.lower() == "network_status":
                        logger.debug(
                            f"Network status field '{field_name}' -> '{final_field_value}'"
                        )
                    else:
                        logger.debug(
                            f"Regular field '{field_name}' -> '{final_field_value}'"
                        )

                # Clean the field value
                if final_field_value and str(final_field_value).strip().lower() not in [
                    "",
                    "texted",
                ]:
                    cleaned_field_value = str(final_field_value).strip()
                else:
                    cleaned_field_value = None

                # Create verification value record
                new_value = EligibilityVerificationValues(
                    tenantid=tenant_id,
                    eligibility_verification_insplanid=iv_insplan_id,
                    practicefieldid=practicefield_id,
                    fieldvalue=cleaned_field_value,
                    ismanuallyentered=False,
                    source="spreadsheet",
                    datecaptured=current_time,
                    adacodeid=ada_code_id,
                    createdby=created_by,
                    lastmodifiedby=last_modified_by,
                    createddate=current_time,
                    lastupdateddate=current_time,
                    additional_data='{"lifetimeMaximum":""}',
                )

                new_values.append(new_value)

            # Bulk insert all values
            db.session.add_all(new_values)
            db.session.commit()

            logger.info(
                f"Successfully created {len(new_values)} verification values records"
            )
            logger.info(
                f"Network status '{network_status}' applied to {network_fields_updated} fields"
            )

            return len(new_values), network_status

        except Exception as e:
            logger.error(
                f"Error creating verification values with network status: {str(e)}"
            )
            db.session.rollback()
            raise Exception(
                f"Failed to create verification values with network status: {str(e)}"
            )

    def _get_network_status(self, practice_id, insurance_name, tenant_id):
        """Determine network status based on practice-insurance association"""
        try:
            logger.info(
                f"Checking network status for practice {practice_id} and insurance '{insurance_name}'"
            )

            from models.practice_insurance_associations import (
                PracticeInsuranceAssociation,
            )
            from models.insurance_provider import InsuranceProvider
            from sqlalchemy import func

            # Find insurance provider
            insurance_provider = InsuranceProvider.query.filter(
                func.lower(func.trim(InsuranceProvider.providername))
                == insurance_name.lower().strip(),
                InsuranceProvider.tenantid == tenant_id,
                InsuranceProvider.isactive,
            ).first()

            if not insurance_provider:
                logger.warning(
                    f"Insurance provider '{insurance_name}' not found - returning Out-Network"
                )
                return "Out-Network"

            # Check for active association
            association = PracticeInsuranceAssociation.query.filter_by(
                practiceid=practice_id,
                insuranceproviderid=insurance_provider.insuranceproviderid,
                isactive=True,
            ).first()

            if association:
                network_status = association.networkstatus or "In-Network"
                logger.info(f"Found association with status: {network_status}")
                return network_status
            else:
                logger.info("No active association found - returning Out-Network")
                return "Out-Network"

        except Exception as e:
            logger.error(f"Error determining network status: {str(e)}")
            return "Out-Network"

    # Replace your existing DAO functions with these corrected ones:

    # def create_patient(self, tenant_id, fname, lname, middle_i, birthdate, idnumber,
    #                    subscriber_name, subscriber_dob, relationship,
    #                    insurance_name, insurance_tel, created_by, last_modified_by):
    #     """Create patient record using correct Patient model with ID number"""
    #     try:
    #         logger.info(f"Creating patient record: {fname} {lname} with ID: {idnumber}")
    #
    #         # Normalize ID number before storing
    #         normalized_idnumber = self._normalize_id_number(idnumber)
    #
    #         # Use the correct Patient model with correct field names
    #         new_patient = Patient(
    #             tenantid=tenant_id,
    #             fname=fname,
    #             lname=lname,
    #             middlei=middle_i,
    #             birthdate=birthdate,
    #             idnumber=normalized_idnumber,  # Add normalized ID number
    #             createdby=created_by,
    #             lastmodifiedby=last_modified_by,
    #             createddate=datetime.now(),
    #             lastupdateddate=datetime.now(),
    #             # Add these new fields to the existing Patient creation
    #             subscriber_name=subscriber_name,
    #             subscriber_dob=subscriber_dob,
    #             relationship=relationship,
    #             insurance_name=insurance_name,
    #             insurance_tel=insurance_tel
    #         )
    #
    #         # Add to session and commit
    #         db.session.add(new_patient)
    #         db.session.commit()
    #
    #         logger.info(f"Patient record created successfully with ID: {new_patient.patient_id}")
    #         return new_patient.patient_id
    #
    #     except Exception as e:
    #         logger.error(f"Error creating patient record: {str(e)}")
    #         db.session.rollback()
    #         raise Exception(f"Failed to create patient: {str(e)}")
    def create_patient(
        self,
        tenant_id,
        fname,
        lname,
        middle_i,
        birthdate,
        idnumber,
        subscriber_name,
        subscriber_dob,
        relationship,
        insurance_name,
        insurance_tel,
        created_by,
        last_modified_by,
    ):
        """Enhanced create patient method with all fields"""
        try:
            logger.info(
                f"Creating patient record: {fname} {lname} with DOB: {birthdate}"
            )

            # Normalize ID number before storing (if provided)
            normalized_idnumber = (
                self._normalize_id_number(idnumber) if idnumber else None
            )

            # Create new patient with all fields
            new_patient = Patient(
                tenantid=tenant_id,
                fname=fname,
                lname=lname,
                middlei=middle_i,
                birthdate=birthdate,
                idnumber=normalized_idnumber,
                createdby=created_by,
                lastmodifiedby=last_modified_by,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
                # Insurance and subscriber related fields
                subscriber_name=subscriber_name,
                subscriber_dob=subscriber_dob,
                relationship=relationship,
                insurance_name=insurance_name,
                insurance_tel=insurance_tel,
            )

            # Add to session and commit
            db.session.add(new_patient)
            db.session.commit()

            logger.info(
                f"Patient record created successfully with ID: {new_patient.patient_id}"
            )
            return new_patient.patient_id

        except Exception as e:
            logger.error(f"Error creating patient record: {str(e)}")
            db.session.rollback()
            raise Exception(f"Failed to create patient: {str(e)}")

    def _normalize_id_number(self, idnumber):
        """Normalize ID number by removing spaces and converting to uppercase"""
        if not idnumber:
            return ""

        # Remove all spaces and convert to uppercase for consistent comparison
        normalized = str(idnumber).replace(" ", "").replace("-", "").upper().strip()
        return normalized

    def check_duplicate_patient(self, fname, lname, birthdate, idnumber, tenant_id):
        """Check if patient already exists based on name, DOB, and ID number"""
        try:
            # Normalize the input data
            normalized_idnumber = self._normalize_id_number(idnumber)
            full_name_input = f"{fname} {lname}".strip().lower()

            logger.info(
                f"Checking for duplicate patient: {full_name_input}, DOB: {birthdate}, ID: {normalized_idnumber}"
            )

            # Query using correct Patient model

            patients = Patient.query.filter(
                Patient.birthdate == birthdate, Patient.tenantid == tenant_id
            ).all()

            # Check each patient for name and ID number match
            for patient in patients:
                # Compare full names (case-insensitive)
                db_full_name = f"{patient.fname} {patient.lname}".strip().lower()

                # Compare normalized ID numbers
                db_normalized_idnumber = self._normalize_id_number(patient.idnumber)

                if (
                    db_full_name == full_name_input
                    and db_normalized_idnumber == normalized_idnumber
                ):
                    logger.info(f"DUPLICATE FOUND: Patient ID {patient.patient_id}")
                    logger.info(
                        f"  DB Name: '{db_full_name}' == Input: '{full_name_input}'"
                    )
                    logger.info(
                        f"  DB ID: '{db_normalized_idnumber}' == Input: '{normalized_idnumber}'"
                    )
                    logger.info(f"  DOB Match: {patient.birthdate} == {birthdate}")

                    return patient.patient_id

            logger.info("No duplicate patient found - will create new patient")
            return None

        except Exception as e:
            logger.error(f"Error checking for duplicate patient: {str(e)}")
            raise Exception(f"Failed to check duplicate patient: {str(e)}")

    def _get_auto_assignment_orm(self, practice_id, tenant_id):
        """Get employee ID for auto-assignment based on rules using ORM"""
        try:
            logger.info(f"Checking assignment rules for practice {practice_id}")

            # Query assignment rules using ORM with join to check employee status
            assignment_rule = (
                db.session.query(
                    EligibilityVerificationAssignmentRules.assignedto,
                    Employee.is_active,
                )
                .join(
                    Employee,
                    EligibilityVerificationAssignmentRules.assignedto
                    == Employee.emp_id,
                )
                .filter(
                    EligibilityVerificationAssignmentRules.practiceid == practice_id,
                    EligibilityVerificationAssignmentRules.tenantid == tenant_id,
                    EligibilityVerificationAssignmentRules.condition
                    == "when EV record created",
                    EligibilityVerificationAssignmentRules.isactive,
                    EligibilityVerificationAssignmentRules.issystemdefault,
                )
                .order_by(EligibilityVerificationAssignmentRules.ruleid.asc())
                .first()
            )

            if assignment_rule:
                assigned_to, employee_is_active = assignment_rule

                # Check if employee is active
                if employee_is_active:
                    logger.info(
                        f"Assignment rule found: Employee {assigned_to} for practice {practice_id}"
                    )
                    return assigned_to
                else:
                    logger.warning(
                        f"Assignment rule found but employee {assigned_to} is inactive - skipping assignment"
                    )
                    return None
            else:
                logger.info(f"No assignment rules found for practice {practice_id}")
                return None

        except Exception as e:
            logger.error(f"Error getting auto assignment: {str(e)}")
            return None

    def _get_next_verification_label(self, tenant_id):
        """Get the next verification label number for a tenant"""
        try:
            # Get the maximum verification label for this tenant
            max_label = (
                db.session.query(db.func.max(EligibilityVerification.verificationlabel))
                .filter(EligibilityVerification.tenantid == tenant_id)
                .scalar()
            )

            # Return next number (or start from 1 if no records exist)
            next_label = (max_label or 0) + 1
            logger.info(f"Next verification label for tenant {tenant_id}: {next_label}")
            return next_label

        except Exception as e:
            logger.error(f"Error getting next verification label: {str(e)}")
            return 1  # Default to 1 if error occurs

    def create_insurance_verification(
        self,
        tenant_id,
        patient_id,
        practice_id,
        summary_first_name,
        summary_last_name,
        summary_dob,
        summary_carrier,
        created_by,
        last_modified_by,
        current_user=None,
        bypass_status_check=False,
    ):
        """Create insurance_verification record with insurance-specific status checking"""
        try:
            logger.info(
                f"Creating insurance_verification record for patient ID: {patient_id}, insurance: {summary_carrier}"
            )

            # Enhanced: Check for existing EV records with restricted statuses for THIS specific insurance
            from sqlalchemy import and_, or_, func

            # ===== NEW: RESOLVE INSURANCE PROVIDER ID =====
            insurance_provider_id = None

            if summary_carrier:
                logger.info(f"Resolving insurance provider for: '{summary_carrier}'")
                cleaned_insurance_name = summary_carrier.strip().lower()

                try:
                    # Try to find existing insurance provider by name
                    existing_provider = InsuranceProvider.query.filter(
                        func.lower(func.trim(InsuranceProvider.providername))
                        == cleaned_insurance_name,
                        InsuranceProvider.isactive,
                    ).first()

                    if existing_provider:
                        insurance_provider_id = existing_provider.insuranceproviderid
                        logger.info(
                            f"Found existing insurance provider ID: {insurance_provider_id} for '{summary_carrier}'"
                        )
                    else:
                        logger.info(
                            f"No existing insurance provider found for '{summary_carrier}'"
                        )
                        # Optionally create new provider here if business logic requires it
                        # For now, we'll leave it as None

                except Exception as provider_error:
                    logger.error(
                        f"Error resolving insurance provider: {str(provider_error)}"
                    )
                    insurance_provider_id = None
            else:
                logger.info(
                    "No insurance carrier provided, insuranceproviderid will be None"
                )

            # NEW: Check bypass_status_check parameter before performing status validation
            if not bypass_status_check:
                restricted_statuses = [
                    "in progress",
                    "inprogress",
                    "open",
                    "new",
                    "status_new",
                    "pending",
                ]

                # Insurance-specific status checking
                existing_verification = (
                    db.session.query(EligibilityVerification)
                    .filter(
                        and_(
                            EligibilityVerification.patient_id == patient_id,
                            EligibilityVerification.tenantid == tenant_id,
                            EligibilityVerification.insuranceproviderid
                            == insurance_provider_id,
                            EligibilityVerification.practiceid == practice_id,
                            func.lower(
                                func.trim(EligibilityVerification.summarycarrier)
                            )
                            == summary_carrier.lower().strip(),
                            or_(
                                func.lower(
                                    EligibilityVerification.verificationstatus
                                ).in_(restricted_statuses),
                                func.lower(EligibilityVerification.currentstatus).in_(
                                    restricted_statuses
                                ),
                            ),
                        )
                    )
                    .order_by(EligibilityVerification.verificationid.desc())
                    .first()
                )

                if existing_verification:
                    # Found existing EV with restricted status for THIS insurance - skip EV creation
                    logger.info(
                        f"Found existing EV {existing_verification.verificationid} with restricted status "
                        f"'{existing_verification.verificationstatus or existing_verification.currentstatus}' "
                        f"for patient {patient_id} with insurance '{summary_carrier}' - skipping EV creation"
                    )
                    return None  # Return None to indicate EV was not created

                # No existing EV with restricted status for this insurance - proceed with EV creation
                logger.info(
                    f"No existing EV with restricted status found for patient {patient_id} with insurance '{summary_carrier}' - proceeding with EV creation"
                )
            else:
                logger.info(
                    f"Bypassing status check for patient {patient_id} with insurance '{summary_carrier}' - allowing EV creation despite existing verifications"
                )

            # Get the next verification label number
            next_label = self._get_next_verification_label(tenant_id)

            # Create new EligibilityVerification instance
            new_verification = EligibilityVerification(
                tenantid=tenant_id,
                patient_id=patient_id,
                practiceid=practice_id,
                insuranceproviderid=insurance_provider_id,  # ✅ NEW: Add insurance provider ID
                summaryfirstname=summary_first_name,
                summarylastname=summary_last_name,
                summarydob=summary_dob,
                summarycarrier=summary_carrier,  # This is the key field for insurance-specific checking
                verificationstatus="Open",
                currentstatus="New",
                verificationlabel=next_label,
                sourcetype="File",
                createdby=created_by,
                lastmodifiedby=last_modified_by,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
            )

            # Add to session and flush to get the ID
            db.session.add(new_verification)
            db.session.flush()

            # Check for auto-assignment rules
            assigned_employee_id = self._get_auto_assignment_orm(practice_id, tenant_id)

            if assigned_employee_id:
                # Update the verification with assignment
                new_verification.currentowner = assigned_employee_id
                new_verification.assignedto = assigned_employee_id
                new_verification.assignedby = created_by
                new_verification.assigneddate = datetime.now()
                logger.info(
                    f"EV record {new_verification.verificationid} auto-assigned to employee {assigned_employee_id}"
                )
                # In create_patient_insurance_provider_relationship method
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action="EV auto assignment using assignment rules",
                        status="SUCCESS",
                        activity_type_id=55,  # SPR008 - Patient insurance provider created from spreadsheet
                        comments="Auto assignment",
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to log insurance provider relationship: {str(e)}"
                    )
            else:
                logger.info(
                    f"No assignment rule found for practice {practice_id} - currentowner remains NULL"
                )

            # Commit the transaction
            db.session.commit()

            logger.info(
                f"Insurance verification record created successfully with ID: {new_verification.verificationid} for insurance: {summary_carrier}"
            )
            return new_verification.verificationid

        except Exception as e:
            logger.error(f"Error creating insurance_verification record: {str(e)}")
            db.session.rollback()
            raise Exception(f"Failed to create insurance verification: {str(e)}")

    def create_insurance_verification_insplan(
        self, tenant_id, verification_id, plan_num, created_by, last_modified_by
    ):
        """Create insurance_verification_insplan record using ORM"""
        try:
            logger.info(
                f"Creating insurance_verification_insplan record for verification ID: {verification_id}"
            )

            # Create new EligibilityVerificationInsPlan instance
            new_iv_insplan = EligibilityVerificationInsPlan(
                tenantid=tenant_id,
                verificationid=verification_id,
                plannum=plan_num,
                verificationdate=datetime.now(),
                verificationstatus="Pending",
                isactive=True,
                createdby=created_by,
                lastmodifiedby=last_modified_by,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
            )

            # Add to session and commit
            db.session.add(new_iv_insplan)
            db.session.commit()

            logger.info(
                f"Insurance verification insplan record created successfully with ID: {new_iv_insplan.iv_insplan_id}"
            )
            return new_iv_insplan.iv_insplan_id

        except Exception as e:
            logger.error(
                f"Error creating insurance_verification_insplan record: {str(e)}"
            )
            db.session.rollback()
            raise Exception(
                f"Failed to create insurance verification insplan: {str(e)}"
            )

    def create_insurance_verification_values(
        self,
        tenant_id,
        iv_insplan_id,
        practice_fields,
        patient_data,
        created_by,
        last_modified_by,
    ):
        """Create insurance_verification_values records for all practice fields using ORM"""
        try:
            logger.info(
                f"Creating insurance_verification_values records for iv_insplan_id: {iv_insplan_id}"
            )
            logger.info(f"Processing {len(practice_fields)} practice fields")

            # Get all ADA code descriptions at once for efficiency
            ada_code_ids = [
                field.get("adacodeid")
                for field in practice_fields
                if field.get("adacodeid")
            ]
            ada_descriptions = {}

            if ada_code_ids:
                logger.info(f"Fetching ADA descriptions for codes: {ada_code_ids}")
                ada_codes = AdaCodeMaster.query.filter(
                    AdaCodeMaster.adacodeid.in_(ada_code_ids),
                    AdaCodeMaster.isactive,
                ).all()

                ada_descriptions = {ada.adacodeid: ada.description for ada in ada_codes}
                logger.info(
                    f"Loaded {len(ada_descriptions)} ADA code descriptions: {ada_descriptions}"
                )
            else:
                logger.info("No ADA codes found in practice fields")

            # Prepare list of new records
            new_values = []
            current_time = datetime.now()

            for field in practice_fields:
                practicefield_id = field["practicefieldid"]
                field_name = field["fieldname"]
                ada_code_id = field.get("adacodeid")

                logger.debug(
                    f"Processing field: {field_name}, ADA Code ID: {ada_code_id}"
                )

                # Get field value from patient data (None if not present)
                original_field_value = patient_data.get(field_name)

                # Clean the field value
                if original_field_value and str(
                    original_field_value
                ).strip().lower() not in ["", "texted"]:
                    cleaned_field_value = str(original_field_value).strip()
                else:
                    cleaned_field_value = None

                # Determine what to store in fieldvalue
                final_field_value = cleaned_field_value  # Default: store patient data

                # CRITICAL FIX: For ADA code fields, store the ADA description instead
                if ada_code_id and ada_code_id in ada_descriptions:
                    ada_description = ada_descriptions[ada_code_id]
                    final_field_value = ada_description  # Store ADA description regardless of patient data
                    logger.info(
                        f"ADA Field '{field_name}' (ID: {ada_code_id}) -> Storing ADA Description: '{ada_description}'"
                    )
                elif ada_code_id:
                    logger.warning(
                        f"ADA Code ID {ada_code_id} not found in master table for field '{field_name}'"
                    )
                else:
                    logger.debug(
                        f"Non-ADA Field '{field_name}' -> Storing patient data: '{final_field_value}'"
                    )

                # Create new EligibilityVerificationValues instance
                new_value = EligibilityVerificationValues(
                    tenantid=tenant_id,
                    eligibility_verification_insplanid=iv_insplan_id,
                    practicefieldid=practicefield_id,
                    fieldvalue=final_field_value,  # This now contains ADA description for ADA fields
                    ismanuallyentered=False,
                    source="spreadsheet",
                    datecaptured=current_time,
                    adacodeid=ada_code_id,
                    createdby=created_by,
                    lastmodifiedby=last_modified_by,
                    createddate=current_time,
                    lastupdateddate=current_time,
                    additional_data='{"lifetimeMaximum":""}',
                )

                new_values.append(new_value)
                logger.debug(
                    f"Created EV value record for field '{field_name}' with value: '{final_field_value}'"
                )

            # Bulk insert all values
            db.session.add_all(new_values)
            db.session.commit()

            logger.info(
                f"Successfully created {len(new_values)} insurance verification values records"
            )
            return len(new_values)

        except Exception as e:
            logger.error(
                f"Error creating insurance_verification_values records: {str(e)}"
            )
            db.session.rollback()
            raise Exception(f"Failed to create insurance verification values: {str(e)}")

    def verify_practice_exists(self, practice_id):
        """Verify that practice exists in database using ORM"""
        try:
            logger.info(f"Verifying practice exists: {practice_id}")

            # Query using ORM
            practice = Practice.query.filter_by(practiceid=practice_id).first()
            exists = practice is not None

            logger.info(f"Practice {practice_id} exists: {exists}")
            return exists

        except Exception as e:
            logger.error(f"Error verifying practice existence: {str(e)}")
            raise Exception(f"Failed to verify practice: {str(e)}")

    def get_tenant_id_by_practice(self, practice_id):
        """Get tenant ID for a practice using ORM"""
        try:
            logger.info(f"Getting tenant ID for practice: {practice_id}")

            # Query using ORM
            practice = Practice.query.filter_by(practiceid=practice_id).first()

            if practice:
                tenant_id = practice.tenantid
                logger.info(f"Tenant ID for practice {practice_id}: {tenant_id}")
                return tenant_id
            else:
                logger.warning(f"No tenant ID found for practice: {practice_id}")
                return None

        except Exception as e:
            logger.error(f"Error getting tenant ID for practice: {str(e)}")
            raise Exception(f"Failed to get tenant ID: {str(e)}")

    def get_verification_statistics(self, practice_id):
        """Get verification statistics for a practice using ORM"""
        try:
            logger.info(f"Getting verification statistics for practice: {practice_id}")

            # Query using ORM with conditional counting
            from sqlalchemy import func, case

            result = (
                db.session.query(
                    func.count(EligibilityVerification.verificationid).label(
                        "total_verifications"
                    ),
                    func.count(
                        case((EligibilityVerification.currentstatus == "New", 1))
                    ).label("new_verifications"),
                    func.count(
                        case(
                            (EligibilityVerification.currentstatus == "In Progress", 1)
                        )
                    ).label("in_progress_verifications"),
                    func.count(
                        case((EligibilityVerification.currentstatus == "Completed", 1))
                    ).label("completed_verifications"),
                )
                .filter(EligibilityVerification.practiceid == practice_id)
                .first()
            )

            stats = {
                "total_verifications": result.total_verifications if result else 0,
                "new_verifications": result.new_verifications if result else 0,
                "in_progress_verifications": result.in_progress_verifications
                if result
                else 0,
                "completed_verifications": result.completed_verifications
                if result
                else 0,
            }

            logger.info(f"Verification statistics: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error getting verification statistics: {str(e)}")
            raise Exception(f"Failed to get verification statistics: {str(e)}")

    # Add this to your spreadsheet_processing_dao.py

    def create_file_upload_record(
        self,
        filename,
        file_type,
        file_location,
        practice_id,
        patients_processed,
        patients_skipped,
        created_by,
    ):
        """Create file upload record to track spreadsheet processing"""
        try:
            logger.info(f"Creating file upload record for: {filename}")

            # You'll need to import your FileUpload model
            # from models.fileupload import FileUpload

            new_file_upload = FileUpload(
                uploadfilename=filename,
                uploadfiletype=file_type,
                filerecordtype="Spread Sheet Upload",
                filelocation=file_location,  # Path where file was saved
                iv_insplan=None,  # Set if needed
                createddate=datetime.now(),
                practiceid=practice_id,
                lastupdateddate=datetime.now(),
                createdby=created_by,
                lastmodifiedby=created_by,
            )

            db.session.add(new_file_upload)
            db.session.commit()

            logger.info(
                f"File upload record created successfully with ID: {new_file_upload.fileuploadid}"
            )
            return new_file_upload.fileuploadid

        except Exception as e:
            logger.error(f"Error creating file upload record: {str(e)}")
            db.session.rollback()
            raise Exception(f"Failed to create file upload record: {str(e)}")

    def create_patient_practice_relationship(
        self, patient_id, practice_id, created_by, last_modified_by, current_user
    ):
        """Create patient_practice relationship - NEW METHOD"""
        try:
            logger.info(
                f"Creating patient_practice relationship: Patient {patient_id} -> Practice {practice_id}"
            )

            # Check if relationship already exists
            existing_relationship = PatientPractice.query.filter_by(
                patient_id=patient_id, practiceid=practice_id, isactive=True
            ).first()

            if existing_relationship:
                logger.info(
                    f"Patient_practice relationship already exists with ID: {existing_relationship.patientpracticeid}"
                )
                # After creating patient-practice relationship
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action="Patient practice relationship already exists",
                        status="SUCCESS",
                        activity_type_id=37,  # SPR004 - Patient practice created from spreadsheet
                        comments=f"Patient ID: {patient_id}, Practice ID: {practice_id}",
                    )
                except Exception as e:
                    logger.error(f"Failed to log patient-practice creation: {str(e)}")

                return existing_relationship.patientpracticeid

            # Generate practice patient identifier
            practice_patient_identifier = f"P{patient_id:06d}"  # e.g., P000123

            # Create new relationship
            new_patient_practice = PatientPractice(
                patient_id=patient_id,
                practiceid=practice_id,
                practicepatientidentifier=practice_patient_identifier,
                isactive=True,
                datejoined=datetime.now(),
                currentyear=datetime.now().year,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
                createdby=created_by,
                lastmodifiedby=last_modified_by,
            )

            db.session.add(new_patient_practice)
            db.session.commit()

            logger.info(
                f"Patient_practice relationship created successfully with ID: {new_patient_practice.patientpracticeid}"
            )
            # After creating patient-practice relationship
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Patient practice created from spreadsheet: {patient_id}",
                    status="SUCCESS",
                    activity_type_id=36,  # SPR004 - Patient practice created from spreadsheet
                    comments=f"Patient ID: {patient_id}, Practice ID: {practice_id}",
                )
            except Exception as e:
                logger.error(f"Failed to log patient-practice creation: {str(e)}")
            return new_patient_practice.patientpracticeid

        except Exception as e:
            logger.error(f"Error creating patient_practice relationship: {str(e)}")
            db.session.rollback()
            raise Exception(f"Failed to create patient_practice relationship: {str(e)}")

    def create_patient_insurance_provider_relationship(
        self,
        patient_id,
        practice_id,
        tenant_id,
        insurance_name,
        insurance_tel,
        created_by,
        last_modified_by,
        current_user,
    ):
        """Create patient_insurance_provider relationship if it doesn't exist - NEW METHOD"""
        try:
            logger.info(
                f"Creating patient_insurance_provider relationship: Patient {patient_id} -> Insurance: {insurance_name}"
            )

            # Find or create insurance provider record first (optional - you might want to link to existing providers)
            logger.info("=== Starting Insurance Provider Resolution Process ===")
            insurance_provider_id = None

            if insurance_name:
                logger.info(f"Insurance name provided: '{insurance_name}'")
                logger.info(
                    f"Original insurance name length: {len(insurance_name)} characters"
                )

                # Strip whitespace and prepare for comparison
                cleaned_insurance_name = insurance_name.strip().lower()
                logger.info(
                    f"Cleaned insurance name for comparison: '{cleaned_insurance_name}'"
                )

                # Try to find existing insurance provider by name
                logger.info(
                    "Importing required SQLAlchemy functions for database query..."
                )
                from sqlalchemy import func

                logger.info(
                    "Starting database query to find existing insurance provider..."
                )
                logger.info("Query conditions:")
                logger.info(
                    f"  - Provider name (case-insensitive, trimmed): '{cleaned_insurance_name}'"
                )
                logger.info("  - IsActive: True")
                logger.info(f"  - Tenant ID: {tenant_id}")

                try:
                    existing_provider = InsuranceProvider.query.filter(
                        func.lower(func.trim(InsuranceProvider.providername))
                        == cleaned_insurance_name,
                        InsuranceProvider.isactive,
                    ).first()

                    logger.info("Database query executed successfully")

                    if existing_provider:
                        insurance_provider_id = existing_provider.insuranceproviderid
                        logger.info(" FOUND existing insurance provider!")
                        logger.info(f"  - Provider ID: {insurance_provider_id}")
                        logger.info(
                            f"  - Provider Name (DB): '{existing_provider.providername}'"
                        )
                        logger.info(f"  - Is Active: {existing_provider.isactive}")
                        logger.info(
                            f"  - Tenant ID: {getattr(existing_provider, 'tenantid', 'N/A')}"
                        )
                        logger.info(
                            "Using existing provider record - no creation needed"
                        )
                    else:
                        logger.info(" NO existing insurance provider found in database")
                        logger.info("Proceeding to create new insurance provider...")

                        # Optionally create new insurance provider if it doesn't exist
                        logger.info("=== Creating New Insurance Provider ===")
                        try:
                            logger.info("Preparing new InsuranceProvider object...")
                            logger.info("New provider details:")
                            logger.info(
                                f"  - Provider Name: '{insurance_name.strip()}'"
                            )
                            logger.info(f"  - Tenant ID: {tenant_id}")
                            logger.info(
                                f"  - Phone Number: {insurance_tel if insurance_tel else 'None'}"
                            )
                            logger.info(f"  - Created By: {created_by}")
                            logger.info("  - Is Active: True")
                            logger.info(f"  - Created Date: {datetime.now()}")

                            new_provider = InsuranceProvider(
                                providername=insurance_name.strip(),
                                tenantid=tenant_id,  # Fixed: was tenant_id instead of tenantid
                                phonenumber=insurance_tel if insurance_tel else None,
                                isactive=True,
                                createddate=datetime.now(),
                                lastupdateddate=datetime.now(),
                                createdby=created_by,
                                lastmodifiedby=created_by,  # Added this field
                            )
                            logger.info("InsuranceProvider object created successfully")

                            logger.info("Adding new provider to database session...")
                            db.session.add(new_provider)
                            logger.info("Provider added to session")

                            logger.info("Flushing session to get provider ID...")
                            db.session.flush()  # Get ID without committing
                            insurance_provider_id = new_provider.insuranceproviderid
                            logger.info(
                                f" Database flush successful - New Provider ID: {insurance_provider_id}"
                            )

                            logger.info(" CREATED new insurance provider successfully!")
                            logger.info(f"  - New Provider ID: {insurance_provider_id}")
                            logger.info(
                                f"  - Provider Name: '{new_provider.providername}'"
                            )
                            logger.info(f"  - Tenant ID: {new_provider.tenantid}")
                            logger.info(f"  - Phone: {new_provider.phonenumber}")
                            logger.info(f"  - Active Status: {new_provider.isactive}")
                            logger.info(
                                "New provider ready for use (pending transaction commit)"
                            )

                        except Exception as e:
                            logger.error(" FAILED to create new insurance provider!")
                            logger.error(f"Error type: {type(e).__name__}")
                            logger.error(f"Error message: {str(e)}")
                            logger.error(
                                f"Insurance name attempted: '{insurance_name}'"
                            )
                            logger.error(f"Tenant ID: {tenant_id}")
                            logger.error(f"Created by: {created_by}")

                            # Log additional debugging info
                            import traceback

                            logger.error("Full error traceback:")
                            logger.error(traceback.format_exc())

                            logger.warning(
                                "Continuing without insurance provider ID..."
                            )
                            logger.warning(
                                "This may affect downstream processing that depends on provider linking"
                            )
                            # Continue without provider ID
                            insurance_provider_id = None

                except Exception as query_error:
                    logger.error(" CRITICAL: Database query failed!")
                    logger.error(f"Query error type: {type(query_error).__name__}")
                    logger.error(f"Query error message: {str(query_error)}")
                    logger.error(f"Failed while searching for: '{insurance_name}'")

                    # Log the exact query that failed
                    logger.error("Failed query details:")
                    logger.error("  - Table: InsuranceProvider")
                    logger.error(f"  - Search term: '{cleaned_insurance_name}'")
                    logger.error(
                        "  - Conditions: providername (case-insensitive) AND isactive=True"
                    )

                    import traceback

                    logger.error("Database query traceback:")
                    logger.error(traceback.format_exc())

                    logger.warning(
                        "Setting insurance_provider_id to None due to query failure"
                    )
                    insurance_provider_id = None

            else:
                logger.info(" No insurance name provided")
                logger.info("Skipping insurance provider resolution")
                logger.info("insurance_provider_id will remain None")
                insurance_provider_id = None

            # Final status logging
            logger.info("=== Insurance Provider Resolution Complete ===")
            if insurance_provider_id:
                logger.info(
                    f" SUCCESS: Insurance provider resolved with ID: {insurance_provider_id}"
                )
                logger.info(
                    f"Provider name used: '{insurance_name if insurance_name else 'N/A'}'"
                )
            else:
                logger.info(" WARNING: No insurance provider ID obtained")
                logger.info("Reasons could be:")
                logger.info("  1. No insurance name provided")
                logger.info("  2. Database query failed")
                logger.info("  3. Provider creation failed")
                logger.info(
                    "This record will proceed without insurance provider linking"
                )

            logger.info(f"Final insurance_provider_id value: {insurance_provider_id}")
            logger.info("=== End Insurance Provider Resolution ===")

            # Check if relationship already exists for this patient
            existing_relationship = PatientInsuranceProvider.query.filter_by(
                patient_id=patient_id,
                insuranceproviderid=insurance_provider_id,  # ADD THIS LINE
                isactive=True,
            ).first()

            if existing_relationship:
                logger.info(
                    f"Patient_insurance_provider relationship already exists with ID: {existing_relationship.patientinsuranceproviderid}"
                )
                # In create_patient_insurance_provider_relationship method
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action="Patient insurance provider relationship created from spreadsheet",
                        status="SUCCESS",
                        activity_type_id=39,  # SPR008 - Patient insurance provider created from spreadsheet
                        comments=f"Patient ID: {patient_id}, Insurance: {insurance_name}",
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to log insurance provider relationship: {str(e)}"
                    )

                return existing_relationship.patientinsuranceproviderid

            # Create new patient insurance provider relationship
            new_patient_insurance_provider = PatientInsuranceProvider(
                patient_id=patient_id,
                insuranceproviderid=insurance_provider_id,  # Can be None if provider not found/created
                tenantid=tenant_id,
                isactive=True,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
                createdby=created_by,
                lastmodifiedby=last_modified_by,
            )

            db.session.add(new_patient_insurance_provider)
            db.session.commit()

            logger.info(
                f"Patient_insurance_provider relationship created successfully with ID: {new_patient_insurance_provider.patientinsuranceproviderid}"
            )
            # In create_patient_insurance_provider_relationship method
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action="Patient insurance provider relationship created from spreadsheet",
                    status="SUCCESS",
                    activity_type_id=40,  # SPR008 - Patient insurance provider created from spreadsheet
                    comments=f"Patient ID: {patient_id}, Insurance: {insurance_name}",
                )
            except Exception as e:
                logger.error(f"Failed to log insurance provider relationship: {str(e)}")

            return new_patient_insurance_provider.patientinsuranceproviderid

        except Exception as e:
            logger.error(
                f"Error creating patient_insurance_provider relationship: {str(e)}"
            )
            db.session.rollback()
            raise Exception(
                f"Failed to create patient_insurance_provider relationship: {str(e)}"
            )

    def create_patient_insplans_relationship(
        self, patient_id, insplan, tenant_id, created_by, last_modified_by, current_user
    ):
        """Create patient_insplans record using correct PatientInsPlans model"""
        try:
            logger.info(
                f"Creating patient_insplans record for patient ID: {patient_id}"
            )

            # Check if relationship already exists
            existing_relationship = PatientInsPlans.query.filter_by(
                patient_id=patient_id,
                insplan=insplan,  # This can be None
                isactive=True,
            ).first()

            if existing_relationship:
                logger.info(
                    f"Patient_insplans relationship already exists with ID: {existing_relationship.patientinsuranceid}"
                )
                # After creating patient-practice relationship
                try:
                    self.activity_log_service.log_user_activity(
                        user_id=current_user.user_id,
                        user_name=current_user.username,
                        action="Patient practice relationship already exists",
                        status="SUCCESS",
                        activity_type_id=37,  # SPR004 - Patient practice created from spreadsheet
                        comments=f"Patient ID: {patient_id}, Patient-Insplan ID: {existing_relationship.patientinsuranceid}",
                    )
                except Exception as e:
                    logger.error(f"Failed to log patient-practice creation: {str(e)}")

                return existing_relationship.patientinsuranceid

            # Use the correct PatientInsPlans model
            new_patient_insplan = PatientInsPlans(
                patient_id=patient_id,
                insplan=insplan,  # This can be None
                comments=None,
                isactive=True,
                datejoined=datetime.now(),
                createdby=created_by,
                lastmodifiedby=last_modified_by,
                createddate=datetime.now(),
                lastupdateddate=datetime.now(),
            )

            # Add to session and commit
            db.session.add(new_patient_insplan)
            db.session.commit()

            logger.info(
                f"Patient insplans record created successfully with ID: {new_patient_insplan.patientinsuranceid}"
            )
            # After creating patient-practice relationship
            try:
                self.activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Patient practice created from spreadsheet: {patient_id}",
                    status="SUCCESS",
                    activity_type_id=36,  # SPR004 - Patient practice created from spreadsheet
                    comments=f"Patient ID: {patient_id}, Practice ID: {new_patient_insplan.patientinsuranceid}",
                )
            except Exception as e:
                logger.error(f"Failed to log patient-practice creation: {str(e)}")

            return new_patient_insplan.patientinsuranceid

        except Exception as e:
            logger.error(f"Error creating patient_insplans record: {str(e)}")
            db.session.rollback()
            raise Exception(f"Failed to create patient insplans: {str(e)}")

    def find_patient_by_name_dob(self, tenant_id, fname, lname, birthdate):
        """Find existing patient by Name + DOB instead of ID number"""
        try:
            logger.info(f"Searching for patient: {fname} {lname}, DOB: {birthdate}")

            # Normalize the search parameters
            fname_normalized = fname.strip().lower() if fname else ""
            lname_normalized = lname.strip().lower() if lname else ""

            # Query for existing patient with matching name and DOB
            existing_patient = (
                db.session.query(Patient)
                .filter(
                    and_(
                        Patient.tenantid == tenant_id,
                        func.lower(func.trim(Patient.fname)) == fname_normalized,
                        func.lower(func.trim(Patient.lname)) == lname_normalized,
                        Patient.birthdate == birthdate,
                    )
                )
                .first()
            )

            if existing_patient:
                logger.info(
                    f"Found existing patient: {existing_patient.fname} {existing_patient.lname} with ID: {existing_patient.patient_id}"
                )
                return existing_patient.patient_id
            else:
                logger.info(
                    f"No existing patient found for: {fname} {lname}, DOB: {birthdate}"
                )
                return None

        except Exception as e:
            logger.error(f"Error searching for patient by name+DOB: {str(e)}")
            raise Exception(f"Failed to search for patient: {str(e)}")

    def check_patient_verification_status_allows_new_verification(
        self, patient_id, tenant_id, practice_id, insurance_name
    ):
        """Check if patient has any closed verification status that would allow new verification creation"""
        try:
            logger.info(
                f"Checking verification status for patient ID: {patient_id}, practice: {practice_id}, insurance: {insurance_name}"
            )

            # Query for existing eligibility verification records for this patient, practice, and insurance
            existing_verifications = (
                db.session.query(EligibilityVerification)
                .filter(
                    and_(
                        EligibilityVerification.patient_id == patient_id,
                        EligibilityVerification.tenantid == tenant_id,
                        EligibilityVerification.practiceid == practice_id,
                        func.lower(func.trim(EligibilityVerification.summarycarrier))
                        == insurance_name.lower().strip(),
                    )
                )
                .order_by(EligibilityVerification.verificationid.desc())
                .all()
            )

            if not existing_verifications:
                logger.info(
                    f"No existing verification records found for patient {patient_id} - allowing new verification"
                )
                return True

            logger.info(
                f"Found {len(existing_verifications)} existing verification records"
            )

            # Check the verification statuses
            for verification in existing_verifications:
                status = (verification.verificationstatus or "").lower().strip()
                current_status = (verification.currentstatus or "").lower().strip()

                logger.info(
                    f"Verification ID {verification.verificationid}: status='{status}', currentstatus='{current_status}'"
                )

                # If ANY verification has closed status, allow new verification creation
                if status == "closed" or current_status == "closed":
                    logger.info(
                        f"Found closed verification (ID: {verification.verificationid}) - allowing new verification creation"
                    )
                    return True

                # If we find any open/pending/in-progress verification, block creation
                restricted_statuses = [
                    "in progress",
                    "inprogress",
                    "open",
                    "new",
                    "status_new",
                    "pending",
                ]
                if (
                    status in restricted_statuses
                    or current_status in restricted_statuses
                ):
                    logger.info(
                        f"Found active verification (ID: {verification.verificationid}) with status '{status}'/'{current_status}' - blocking new verification"
                    )
                    return False

            # If no closed verifications found and no active ones either, allow creation
            logger.info(
                "No closed or active verifications found - allowing new verification creation"
            )
            return True

        except Exception as e:
            logger.error(f"Error checking patient verification status: {str(e)}")
            # In case of error, be conservative and block creation
            return False
