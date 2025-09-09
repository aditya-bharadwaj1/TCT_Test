from models.patient import Patient
from models.patient_practice import PatientPractice
from models.insurance_provider import InsuranceProvider
from models.patient_insurance_provider import PatientInsuranceProvider
from models import db
from sqlalchemy import and_, or_
import logging

logger = logging.getLogger(__name__)


class PatientDAO:
    def __init__(self):
        pass

    def get_patients_by_practice(self, practice_id, tenant_id, search_term=None, page=1, per_page=20):
        """
        Get all patients for a specific practice with optional search and pagination
        """
        try:
            logger.info(f"DAO: Fetching patients for practice {practice_id}, tenant {tenant_id}")

            # Base query with joins
            query = db.session.query(
                Patient.patient_id,
                Patient.fname,
                Patient.lname,
                Patient.birthdate,
                Patient.phone,
                Patient.email,
                Patient.address,
                Patient.city,
                Patient.state,
                Patient.idnumber,
                Patient.subscriber_name,
                Patient.insurance_name,
                Patient.insurance_tel,
                PatientPractice.practicepatientidentifier
            ).join(
                PatientPractice, Patient.patient_id == PatientPractice.patient_id
            ).filter(
                and_(
                    PatientPractice.practiceid == practice_id,
                    PatientPractice.isactive == True,
                    Patient.tenantid == tenant_id
                )
            )

            # Apply search filter if provided
            if search_term and search_term.strip():
                search_filter = f"%{search_term.strip()}%"
                query = query.filter(
                    or_(
                        Patient.fname.ilike(search_filter),
                        Patient.lname.ilike(search_filter),
                        Patient.email.ilike(search_filter),
                        Patient.phone.ilike(search_filter),
                        Patient.idnumber.ilike(search_filter)
                    )
                )

            # Order by last name, first name
            query = query.order_by(Patient.lname, Patient.fname)

            # Get total count before pagination
            total_count = query.count()

            # Apply pagination
            offset = (page - 1) * per_page
            patients = query.offset(offset).limit(per_page).all()

            logger.info(f"DAO: Found {len(patients)} patients (total: {total_count})")

            return {
                'patients': patients,
                'total_count': total_count,
                'page': page,
                'per_page': per_page,
                'total_pages': (total_count + per_page - 1) // per_page
            }

        except Exception as e:
            logger.error(f"DAO: Error fetching patients for practice {practice_id}: {str(e)}")
            raise Exception(f"Database error retrieving patients: {str(e)}")

    def get_patient_by_id(self, patient_id, tenant_id):
        """
        Get a specific patient by ID
        """
        try:
            logger.info(f"DAO: Fetching patient {patient_id} for tenant {tenant_id}")

            patient = Patient.query.filter_by(
                patient_id=patient_id,
                tenantid=tenant_id
            ).first()

            if not patient:
                logger.warning(f"DAO: Patient {patient_id} not found for tenant {tenant_id}")
                return None

            return patient

        except Exception as e:
            logger.error(f"DAO: Error fetching patient {patient_id}: {str(e)}")
            raise Exception(f"Database error retrieving patient: {str(e)}")

    def get_patient_insurance_providers(self, patient_id, tenant_id):
        """
        Get insurance providers for a specific patient
        """
        try:
            logger.info(f"DAO: Fetching insurance providers for patient {patient_id}")

            # Query insurance providers linked to patient
            # FIX: Use correct column names from your database schema
            providers_query = db.session.query(
                InsuranceProvider.insuranceproviderid,
                InsuranceProvider.providername,
                InsuranceProvider.phonenumber,
                InsuranceProvider.email,
                PatientInsuranceProvider.datejoined.label('datejoined'),  # Fix: use correct column name
                PatientInsuranceProvider.lastrenewed.label('lastrenewed'),  # Fix: use correct column name
                PatientInsuranceProvider.expirydate.label('expirydate'),  # Fix: use correct column name
                PatientInsuranceProvider.isactive.label('isactive')  # Fix: use correct column name
            ).join(
                PatientInsuranceProvider,
                InsuranceProvider.insuranceproviderid == PatientInsuranceProvider.insuranceproviderid
            ).filter(
                and_(
                    PatientInsuranceProvider.patient_id == patient_id,  # Fix: use correct column name
                    PatientInsuranceProvider.isactive == True,
                    InsuranceProvider.tenantid == tenant_id
                )
            ).order_by(InsuranceProvider.providername)

            providers = providers_query.all()

            logger.info(f"DAO: Found {len(providers)} insurance providers for patient {patient_id}")

            return providers

        except Exception as e:
            logger.error(f"DAO: Error fetching insurance providers for patient {patient_id}: {str(e)}")
            raise Exception(f"Database error retrieving insurance providers: {str(e)}")