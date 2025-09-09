from dao.patient_dao import PatientDAO
from dao.eligibility_verification_dao import EligibilityVerificationDAO
from dao.employee_dao import EmployeeDAO
import logging
from models import db
# Import your actual models
from models.patient import Patient
from models.eligibility_verification import EligibilityVerification
from services.eligibility_verification_service import EligibilityVerificationService
from sqlalchemy import and_, or_
logger = logging.getLogger(__name__)


class PatientService:
    def __init__(self):
        self.patient_dao = PatientDAO()
        self.eligibility_dao = EligibilityVerificationDAO()
        self.eligibility_verification_service = EligibilityVerificationService()
        self.employee_dao = EmployeeDAO()

    def get_practice_patients(self, practice_id, tenant_id, search_term=None, page=1, per_page=20):
        """
        Get all patients for a specific practice with business logic
        """
        try:
            logger.info(f"Service: Getting patients for practice {practice_id}")

            # Validate inputs
            if not practice_id or practice_id <= 0:
                raise ValueError("Invalid practice ID")

            if not tenant_id or tenant_id <= 0:
                raise ValueError("Invalid tenant ID")

            if page < 1:
                page = 1

            if per_page < 1 or per_page > 100:
                per_page = 20

            # Get data from DAO
            result = self.patient_dao.get_patients_by_practice(
                practice_id=practice_id,
                tenant_id=tenant_id,
                search_term=search_term,
                page=page,
                per_page=per_page
            )

            # Format for API response
            patients_list = []
            for patient in result['patients']:
                patients_list.append({
                    'id': patient.patient_id,
                    'firstName': patient.fname or '',
                    'lastName': patient.lname or '',
                    'dateOfBirth': patient.birthdate.isoformat() if patient.birthdate else None,
                    'phone': patient.phone or '',
                    'email': patient.email or '',
                    'address': self._format_address(patient.address, patient.city, patient.state),
                    'memberID': patient.idnumber or '',
                    'subscriberName': patient.subscriber_name or '',
                    'insuranceName': patient.insurance_name or '',
                    'insuranceTel': patient.insurance_tel or '',
                    'practicePatientId': patient.practicepatientidentifier or ''
                })

            return {
                'patients': patients_list,
                'pagination': {
                    'page': result['page'],
                    'per_page': result['per_page'],
                    'total_count': result['total_count'],
                    'total_pages': result['total_pages']
                }
            }

        except Exception as e:
            logger.error(f"Service: Error getting practice patients: {str(e)}")
            raise Exception(f"Failed to retrieve patients: {str(e)}")

    def get_patient_eligibility_verifications(self, patient_id, tenant_id, practice_id=None, status=None,
                                              search_term=None, page=1, per_page=20, current_user=None):
        """
        Get all eligibility verification records for a specific patient with role-based access
        """
        try:
            logger.info(f"Service: Getting EV records for patient {patient_id}")

            # Validate inputs
            if not patient_id or patient_id <= 0:
                raise ValueError("Invalid patient ID")

            if not tenant_id or tenant_id <= 0:
                raise ValueError("Invalid tenant ID")

            # Verify patient exists
            patient = self.patient_dao.get_patient_by_id(patient_id, tenant_id)
            if not patient:
                raise ValueError("Patient not found or access denied")

            # Get EV records from DAO with role-based filtering
            result = self.eligibility_dao.get_verifications_by_patient(
                patient_id=patient_id,
                tenant_id=tenant_id,
                practice_id=practice_id,
                status=status,
                search_term=search_term,
                page=page,
                per_page=per_page,
                current_user=current_user
            )

            # Format for API response
            ev_list = []
            for ev in result['verifications']:
                ev_list.append({
                    'id': str(ev.verificationid),
                    'evNumber': f"EV{ev.verificationid}",
                    'verificationid': ev.verificationid,
                    'patientName': f"{ev.summaryfirstname or ''} {ev.summarylastname or ''}".strip(),
                    'practiceName': 'Practice Name',  # You might need to join with practice table
                    'insuranceProvider': ev.summarycarrier or 'Unknown Provider',
                    'insuranceproviderid':ev.insuranceproviderid if ev.insuranceproviderid else None,
                    'dueDate': ev.createddate.strftime('%Y-%m-%d') if ev.createddate else None,
                    'appointmentDate': ev.createddate.strftime('%Y-%m-%d') if ev.createddate else None,
                    'status': ev.verificationstatus,
                    'verificationstatus': ev.verificationstatus,
                    'currentstatus': ev.verificationstatus,
                    'summarydeductible': str(ev.summarydeductible) if ev.summarydeductible else None,
                    'summarydob': ev.summarydob.isoformat() if ev.summarydob else None,
                    'assignedto': ev.assignedto,
                    'assignedby': ev.assignedby,
                    'assigneddate': ev.assigneddate.isoformat() if ev.assigneddate else None,
                    'createddate': ev.createddate.isoformat() if ev.createddate else None,
                    'lastupdateddate': ev.lastupdateddate.isoformat() if ev.lastupdateddate else None,
                    'currentowner': ev.currentowner,
                    'practiceid': ev.practiceid
                })

            # After creating ev_list, add this simple loop:
            for ev in ev_list:
                ev['isRecreatable'] = (
                        ev.get('verificationstatus', '').lower() == 'closed' and
                        not any(
                            other_ev.get('practiceid') == ev.get('practiceid') and
                            other_ev.get('insuranceproviderid') == ev.get('insuranceproviderid') and
                            other_ev.get('verificationstatus', '').lower() != 'closed'
                            for other_ev in ev_list
                        )
                )

            return {
                'verifications': ev_list,
                'pagination': {
                    'page': result['page'],
                    'per_page': result['per_page'],
                    'total_count': result['total_count'],
                    'total_pages': result['total_pages']
                }
            }

        except Exception as e:
            logger.error(f"Service: Error getting patient EV records: {str(e)}")
            raise Exception(f"Failed to retrieve eligibility verifications: {str(e)}")

    # In patient_service.py

    # In patient_service.py - ONLY update this one method, keep everything else intact

    def check_patient_inprogress_verification(self, patient_id, tenant_id, current_user, practice_id=None,
                                              insurance_provider_id=None):
        """
        Check if patient has any InProgress verification for current user
        ENHANCED: Now supports filtering by practice_id and insurance_provider_id
        """
        try:
            logger.info(f"Service: Checking InProgress EV for patient {patient_id}")
            logger.info(
                f"Service: Filters - practice_id: {practice_id}, insurance_provider_id: {insurance_provider_id}")

            # Validate inputs
            if not patient_id or not tenant_id:
                raise ValueError("Missing required parameters")

            # Get InProgress verification with filters
            verification = self.eligibility_dao.get_patient_inprogress_verification(
                patient_id=patient_id,
                tenant_id=tenant_id,
                current_user=current_user,
                practice_id=practice_id,
                insurance_provider_id=insurance_provider_id
            )

            if verification:
                # Get employee info for ownership check
                employee = self.employee_dao.get_employee_by_user_id(current_user.user_id)

                # Determine if user is the owner
                is_owner = False
                current_owner_name = None

                if employee:
                    is_owner = (verification.assignedto == employee.emp_id or
                                verification.currentowner == employee.emp_id)

                    # Get current owner name
                    if verification.currentowner:
                        current_owner = self.employee_dao.get_employee_by_id(verification.currentowner)
                        current_owner_name = current_owner.username if current_owner else None

                logger.info(f"Service: Found InProgress EV {verification.verificationid} for patient {patient_id}")
                logger.info(
                    f"Service: EV details - practice: {verification.practiceid}, provider: {verification.insuranceproviderid}, carrier: {verification.summarycarrier}")
                logger.info(f"Service: User is owner: {is_owner}")

                return {
                    'has_inprogress': True,
                    'verification_id': verification.verificationid,
                    'status': verification.verificationstatus or verification.verificationstatus,
                    'assigned_to': verification.assignedto,
                    'current_owner': verification.currentowner,
                    'current_owner_name': current_owner_name,
                    'is_current_user_owner': is_owner,
                    'current_user_employee_id': employee.emp_id if employee else None,
                    'practice_id': verification.practiceid,
                    'insurance_provider_id': verification.insuranceproviderid,
                    'summary_carrier': verification.summarycarrier
                }
            else:
                logger.info(f"Service: No InProgress EV found for patient {patient_id} with filters")
                return {
                    'has_inprogress': False,
                    'verification_id': None,
                    'status': None,
                    'assigned_to': None,
                    'current_owner': None,
                    'current_owner_name': None,
                    'is_current_user_owner': False,
                    'current_user_employee_id': None,
                    'practice_id': practice_id,
                    'insurance_provider_id': insurance_provider_id,
                    'summary_carrier': None
                }

        except Exception as e:
            logger.error(f"Service: Error checking InProgress EV for patient {patient_id}: {str(e)}")
            raise Exception(f"Service error checking InProgress verification: {str(e)}")

    # KEEP ALL OTHER SERVICE METHODS EXACTLY THE SAME:
    # - get_patient_insurance_providers() - no changes
    # - get_patient_eligibility_verifications() - no changes
    # - All other methods - no changes

    def get_patient_insurance_providers(self, patient_id, tenant_id):
        """
        Get insurance providers for a specific patient
        """
        try:
            logger.info(f"Service: Getting insurance providers for patient {patient_id}")

            # Validate inputs
            if not patient_id or patient_id <= 0:
                raise ValueError("Invalid patient ID")

            if not tenant_id or tenant_id <= 0:
                raise ValueError("Invalid tenant ID")

            # Verify patient exists
            patient = self.patient_dao.get_patient_by_id(patient_id, tenant_id)
            if not patient:
                raise ValueError("Patient not found or access denied")

            # Get insurance providers from DAO
            providers = self.patient_dao.get_patient_insurance_providers(patient_id, tenant_id)

            # Format for API response
            providers_list = []
            for provider in providers:
                providers_list.append({
                    'id': provider.insuranceproviderid,
                    'name': provider.providername or 'Unknown Provider',
                    'phone': provider.phonenumber or '',
                    'email': provider.email or '',
                    'memberID': 'MEMBER123456',  # You might get this from patient.idnumber
                    'groupNumber': 'GRP001',  # You might need to add this to schema
                    'planType': 'PPO',  # You might need to add this to schema
                    'effectiveDate': provider.datejoined.isoformat() if provider.datejoined else None,
                    'expiryDate': provider.expirydate.isoformat() if provider.expirydate else None,
                    'lastRenewed': provider.lastrenewed.isoformat() if provider.lastrenewed else None,
                    'status': 'Active' if provider.isactive else 'Inactive'
                })

            return providers_list

        except Exception as e:
            logger.error(f"Service: Error getting patient insurance providers: {str(e)}")
            raise Exception(f"Failed to retrieve insurance providers: {str(e)}")

    def _format_address(self, address, city, state):
        """
        Helper method to format address
        """
        parts = []
        if address:
            parts.append(address)
        if city:
            parts.append(city)
        if state:
            parts.append(state)
        return ', '.join(parts) if parts else ''

    # Add this method to your PatientService class in patient_service.py

    # Add this method to your PatientService class
    # Updated to use your actual ORM models and field names

    def recreate_patient_verification_record(self, patient_id, original_verification_id, practice_id,
                                             insuranceproviderid, tenant_id, current_user):
        """
        Recreate an eligibility verification record from an existing closed/completed verification
        Uses existing EV creation logic but starts from create_insurance_verification()
        Only copies Patient Information and Insurance Plan section fields
        Updated to use your actual ORM models: Patient, EligibilityVerification, etc.
        """
        try:
            logger.info(f"Service: Recreating EV {original_verification_id} for patient {patient_id}")

            # Validate inputs
            if not patient_id:
                raise ValueError("Invalid patient ID")

            if not original_verification_id:
                raise ValueError("Invalid original verification ID")

            if not practice_id:
                raise ValueError("Invalid practice ID")
            if not insuranceproviderid:
                raise ValueError("Invalid practice ID")

            if not tenant_id:
                raise ValueError("Invalid tenant ID")

            # Verify patient exists using your actual Patient model
            patient = db.session.query(Patient).filter(
                and_(
                    Patient.patient_id == patient_id,
                    Patient.tenantid == tenant_id
                )
            ).first()

            if not patient:
                raise ValueError("Patient not found or access denied")

            logger.info(f"Service: Patient found - {patient.fname} {patient.lname}")

            # Get original verification data using your actual EligibilityVerification model
            original_verification = db.session.query(EligibilityVerification).filter(
                and_(
                    EligibilityVerification.verificationid == original_verification_id,
                    EligibilityVerification.tenantid == tenant_id
                )
            ).first()

            if not original_verification:
                raise ValueError("Original verification not found or access denied")

            # Validate original verification status (only allow recreation from closed/completed EVs)
            allowed_statuses = ['Closed', 'QC Sign Off', 'closed', 'Completed', 'completed']
            if original_verification.verificationstatus.lower() not in allowed_statuses:
                logger.info(f"Service: Original EV details - Status: {original_verification.verificationstatus}, "
                            f"Carrier: {original_verification.summarycarrier}, Practice: {original_verification.practiceid}")

                raise ValueError(
                    f"Can only recreate from closed/completed verifications. Current status: {original_verification.verificationstatus}")

            logger.info(f"Service: Original EV details - Status: {original_verification.verificationstatus}, "
                        f"Carrier: {original_verification.summarycarrier}, Practice: {original_verification.practiceid}")

            # Get original verification field values (only Patient Information and Insurance Plan sections)
            original_field_values = self.eligibility_dao.get_verification_field_values_by_sections(
                verification_id=original_verification_id,
                tenant_id=tenant_id,
                target_sections = ['Patient Information', 'Insurance Plan', 'Coverage Details']
            )

            logger.info(f"Service: Retrieved {len(original_field_values)} field values from target sections")

            # Get practice verification fields for this practice
            practice_fields = self.eligibility_dao.get_practice_verification_fields(
                practice_id=practice_id,
                tenant_id=tenant_id
            )

            logger.info(f"Service: Retrieved {len(practice_fields)} practice fields")

            # Call EligibilityVerificationService to recreate the verification
            result = self.eligibility_verification_service.recreate_verification_record(
                patient_id=patient_id,
                original_verification=original_verification,
                original_field_values=original_field_values,
                practice_id=practice_id,
                insuranceproviderid = insuranceproviderid,
                practice_fields=practice_fields,
                tenant_id=tenant_id,
                current_user=current_user
            )

            logger.info(f"Service: Successfully recreated EV - New verification ID: {result['new_verification_id']}")

            return result

        except Exception as e:
            logger.error(f"Service: Error recreating verification record: {str(e)}")
            import traceback
            logger.error(f"Stack trace: {traceback.format_exc()}")
            raise Exception(f"Failed to recreate verification record: {str(e)}")

    def _validate_recreate_permissions(self, original_verification, current_user):
        """
        Validate if current user has permission to recreate the given verification
        Uses actual role-based access control logic
        """
        try:
            # Import your actual models
            # from models.employee import Employee

            # Check if user has access to view the original verification
            # This uses existing access control logic
            accessible_verification = self.eligibility_dao.get_verification_by_id(
                verification_id=original_verification.verificationid,
                tenant_id=current_user.tenant_id,
                current_user=current_user
            )

            if not accessible_verification:
                raise ValueError("Access denied: You do not have permission to recreate this verification")

            return True

        except Exception as e:
            logger.error(f"Service: Error validating recreate permissions: {str(e)}")
            raise ValueError(f"Permission validation failed: {str(e)}")
