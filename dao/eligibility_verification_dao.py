from models import db
from models.eligibility_verification import EligibilityVerification
from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
from models.eligibility_verification_values import EligibilityVerificationValues
from models.practice import Practice
from models.practice_verification_field import PracticeVerificationField
from models.verification_field import VerificationField
from models.employee import Employee
from models.eligibility_verification_valuechangelog import (
    EligibilityVerificationValueChangelog,
)
import json
from sqlalchemy import and_, or_, desc, asc, func
from sqlalchemy.orm import aliased
from models.user import User
from models.eligibility_verification_questions_response import (
    EligibilityVerificationQuestionResponse,
)
from models.eligibility_verification_comments import EligibilityVerificationComments
from models.practice_verification_field_questions import (
    PracticeVerificationFieldQuestion,
)
from models.ada_code_master import AdaCodeMaster
from datetime import datetime, timezone
import logging
import os


def setup_logging():
    """Configure logging for the application"""
    # Create logs directory if it doesn't exist
    logs_dir = "logs"
    if not os.path.exists(logs_dir):
        os.makedirs(logs_dir)

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,  # Set to INFO level to see INFO messages
        format="%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
        handlers=[
            # Console handler - shows logs in terminal
            logging.StreamHandler(),
            # File handler - saves logs to file
            logging.FileHandler(os.path.join(logs_dir, "app.log")),
        ],
    )

    # Set specific logger levels if needed
    # For example, to reduce noise from other libraries:
    logging.getLogger("werkzeug").setLevel(
        logging.WARNING
    )  # Reduce Flask's built-in server logs
    logging.getLogger("urllib3").setLevel(logging.WARNING)  # Reduce HTTP library logs

    logging.info("Logging configuration initialized")


# Initialize logging BEFORE creating the logger
setup_logging()

logger = logging.getLogger(__name__)


class EligibilityVerificationDAO:
    def get_verifications_with_details(
        self,
        tenant_id,
        current_user,
        practice_id=None,
        status_filter=None,
        search_term=None,
        page=1,
        per_page=50,
        sort_by="verificationid",
        sort_order="desc",
    ):
        try:
            logger.info(
                f"Fetching verifications for tenant: {tenant_id}, user: {current_user.username}, role: {current_user.user_role}"
            )

            query = (
                db.session.query(
                    EligibilityVerification.verificationid,
                    EligibilityVerification.tenantid,
                    EligibilityVerification.patient_id,
                    EligibilityVerification.practiceid,
                    EligibilityVerification.summaryfirstname,
                    EligibilityVerification.summarylastname,
                    EligibilityVerification.summarydob,
                    EligibilityVerification.summarycarrier,
                    EligibilityVerification.summarydeductible,
                    EligibilityVerification.verificationstatus,
                    EligibilityVerification.currentstatus,
                    EligibilityVerification.assignedto,
                    EligibilityVerification.assignedby,
                    EligibilityVerification.assigneddate,
                    EligibilityVerification.createddate,
                    EligibilityVerification.lastupdateddate,
                    EligibilityVerification.createdby,
                    EligibilityVerification.lastmodifiedby,
                    EligibilityVerification.currentowner,
                    Employee.username.label("current_owner_name"),
                    Practice.practicename,
                )
                .outerjoin(
                    Practice, EligibilityVerification.practiceid == Practice.practiceid
                )
                .outerjoin(
                    Employee, EligibilityVerification.currentowner == Employee.emp_id
                )
                .filter(EligibilityVerification.tenantid == tenant_id)
            )
            query = query.filter(
                and_(
                    EligibilityVerification.verificationstatus != "Closed",
                    EligibilityVerification.currentstatus != "Closed",
                )
            )
            logger.info("Applied filter to exclude closed records from dashboard view")
            # MODIFIED: Updated role-based filtering logic
            if current_user.user_role == "admin":
                # Admin can ONLY see UNASSIGNED records
                logger.info("Admin access - showing only unassigned records")
                query = query.filter(EligibilityVerification.currentowner.is_(None))

            elif current_user.user_role == "Day Shift lead":
                # Day Shift Lead can see UNASSIGNED records AND records assigned to them
                current_employee = Employee.query.filter_by(
                    user_id=current_user.user_id, tenant_id=tenant_id, is_active=True
                ).first()

                if current_employee:
                    logger.info(
                        f"Day Shift Lead access - showing unassigned records and records assigned to emp_id: {current_employee.emp_id}"
                    )
                    query = query.filter(
                        or_(
                            EligibilityVerification.currentowner.is_(None),
                            EligibilityVerification.currentowner
                            == current_employee.emp_id,
                        )
                    )
                else:
                    logger.warning(
                        f"No employee record found for Day Shift Lead {current_user.user_id}"
                    )
                    return {
                        "verifications": [],
                        "total_count": 0,
                        "page": page,
                        "per_page": per_page,
                        "total_pages": 0,
                    }

            elif current_user.user_role == "Night Shift Lead":
                # Night Shift Lead can only see records assigned to them
                current_employee = Employee.query.filter_by(
                    user_id=current_user.user_id, tenant_id=tenant_id, is_active=True
                ).first()

                if current_employee:
                    logger.info(
                        f"Night Shift Lead access - showing only records assigned to emp_id: {current_employee.emp_id}"
                    )
                    query = query.filter(
                        EligibilityVerification.currentowner == current_employee.emp_id
                    )
                else:
                    logger.warning(
                        f"No employee record found for Night Shift Lead {current_user.user_id}"
                    )
                    return {
                        "verifications": [],
                        "total_count": 0,
                        "page": page,
                        "per_page": per_page,
                        "total_pages": 0,
                    }

            else:
                # Day Shift Executive, Night Shift Executive, Quality Control
                # Can only see records assigned to them
                current_employee = Employee.query.filter_by(
                    user_id=current_user.user_id, tenant_id=tenant_id, is_active=True
                ).first()

                if current_employee:
                    logger.info(
                        f"Executive/QC access - showing only records assigned to emp_id: {current_employee.emp_id}"
                    )
                    query = query.filter(
                        EligibilityVerification.currentowner == current_employee.emp_id
                    )
                else:
                    logger.warning(
                        f"No employee record found for user {current_user.user_id}"
                    )
                    return {
                        "verifications": [],
                        "total_count": 0,
                        "page": page,
                        "per_page": per_page,
                        "total_pages": 0,
                    }

            # Continue with existing filters...
            if practice_id:
                query = query.filter(EligibilityVerification.practiceid == practice_id)

            if status_filter and status_filter.lower() != "all":
                query = query.filter(
                    or_(
                        EligibilityVerification.verificationstatus.ilike(
                            f"%{status_filter}%"
                        ),
                        EligibilityVerification.currentstatus.ilike(
                            f"%{status_filter}%"
                        ),
                    )
                )

            if search_term:
                search_pattern = f"%{search_term}%"
                query = query.filter(
                    or_(
                        EligibilityVerification.summaryfirstname.ilike(search_pattern),
                        EligibilityVerification.summarylastname.ilike(search_pattern),
                        EligibilityVerification.summarycarrier.ilike(search_pattern),
                        Practice.practicename.ilike(search_pattern),
                        db.func.concat(
                            "EV", EligibilityVerification.verificationid
                        ).ilike(search_pattern),
                    )
                )

            if sort_order.lower() == "desc":
                query = query.order_by(
                    desc(
                        getattr(
                            EligibilityVerification,
                            sort_by,
                            EligibilityVerification.verificationid,
                        )
                    )
                )
            else:
                query = query.order_by(
                    asc(
                        getattr(
                            EligibilityVerification,
                            sort_by,
                            EligibilityVerification.verificationid,
                        )
                    )
                )

            offset = (page - 1) * per_page
            total_count = query.count()
            results = query.offset(offset).limit(per_page).all()

            logger.info(
                f"Found {total_count} total verifications for user {current_user.username}, returning {len(results)} for page {page}"
            )

            return {
                "verifications": results,
                "total_count": total_count,
                "page": page,
                "per_page": per_page,
                "total_pages": (total_count + per_page - 1) // per_page,
            }

        except Exception as e:
            logger.error(f"Error fetching verifications: {str(e)}")
            raise Exception(f"Database error retrieving verifications: {str(e)}")

    # def get_verification_by_id(self, verification_id, tenant_id, current_user):
    #     try:
    #         logger.info(f"Fetching verification ID: {verification_id} for tenant: {tenant_id}, user: {current_user.username}")

    #         query = db.session.query(
    #             EligibilityVerification.verificationid,
    #             EligibilityVerification.tenantid,
    #             EligibilityVerification.patient_id,
    #             EligibilityVerification.practiceid,
    #             EligibilityVerification.summaryfirstname,
    #             EligibilityVerification.summarylastname,
    #             EligibilityVerification.summarydob,
    #             EligibilityVerification.summarycarrier,
    #             EligibilityVerification.summarydeductible,
    #             EligibilityVerification.verificationstatus,
    #             EligibilityVerification.currentstatus,
    #             EligibilityVerification.assignedto,
    #             EligibilityVerification.assignedby,
    #             EligibilityVerification.assigneddate,
    #             EligibilityVerification.createddate,
    #             EligibilityVerification.lastupdateddate,
    #             EligibilityVerification.createdby,
    #             EligibilityVerification.lastmodifiedby,
    #             EligibilityVerification.currentowner,
    #             Employee.username.label("current_owner_name"),
    #             Practice.practicename
    #         ).outerjoin(
    #             Practice,
    #             EligibilityVerification.practiceid == Practice.practiceid
    #         ).outerjoin(
    #             Employee,
    #             EligibilityVerification.currentowner == Employee.emp_id
    #         ).filter(
    #             and_(
    #                 EligibilityVerification.verificationid == verification_id,
    #                 EligibilityVerification.tenantid == tenant_id
    #             )
    #         )

    #         # NEW: Role-based access control for single record
    #         unrestricted_roles = ['admin', 'Day Shift Lead', 'Night Shift Lead']

    #         if current_user.user_role not in unrestricted_roles:
    #             # Get current user's employee ID
    #             from models.employee import Employee as EmpModel
    #             current_employee = EmpModel.query.filter_by(
    #                 user_id=current_user.user_id,
    #                 tenant_id=tenant_id,
    #                 is_active=True
    #             ).first()

    #             if current_employee:
    #                 query = query.filter(EligibilityVerification.currentowner == current_employee.emp_id)
    #             else:
    #                 logger.warning(f"No employee record found for user {current_user.user_id}")
    #                 return None

    #         result = query.first()

    #         if result:
    #             logger.info(f"Verification found: {verification_id}")
    #         else:
    #             logger.warning(f"Verification not found or access denied: {verification_id}")

    #         return result

    #     except Exception as e:
    #         logger.error(f"Error fetching verification {verification_id}: {str(e)}")
    #         raise Exception(f"Database error retrieving verification: {str(e)}")
    def get_verification_by_id(self, verification_id, tenant_id, current_user):
        try:
            logger.info(
                f"Fetching verification ID: {verification_id} for tenant: {tenant_id}, user: {current_user.username}"
            )

            query = (
                db.session.query(
                    EligibilityVerification.verificationid,
                    EligibilityVerification.tenantid,
                    EligibilityVerification.patient_id,
                    EligibilityVerification.practiceid,
                    EligibilityVerification.summaryfirstname,
                    EligibilityVerification.summarylastname,
                    EligibilityVerification.summarydob,
                    EligibilityVerification.summarycarrier,
                    EligibilityVerification.summarydeductible,
                    EligibilityVerification.verificationstatus,
                    EligibilityVerification.currentstatus,
                    EligibilityVerification.assignedto,
                    EligibilityVerification.assignedby,
                    EligibilityVerification.assigneddate,
                    EligibilityVerification.createddate,
                    EligibilityVerification.lastupdateddate,
                    EligibilityVerification.createdby,
                    EligibilityVerification.lastmodifiedby,
                    EligibilityVerification.currentowner,
                    Employee.username.label("current_owner_name"),
                    Practice.practicename,
                )
                .outerjoin(
                    Practice, EligibilityVerification.practiceid == Practice.practiceid
                )
                .outerjoin(
                    Employee, EligibilityVerification.currentowner == Employee.emp_id
                )
                .filter(
                    and_(
                        EligibilityVerification.verificationid == verification_id,
                        EligibilityVerification.tenantid == tenant_id,
                    )
                )
            )

            # UPDATED: Remove role-based access control to allow view mode for all users
            # Now ALL users can access verification details (ownership check for edit vs view is done in frontend)

            # REMOVED: The restrictive role-based filtering
            # unrestricted_roles = ['admin', 'Day Shift Lead', 'Night Shift Lead']
            # if current_user.user_role not in unrestricted_roles:
            #     # ... filtering code that prevents access

            result = query.first()

            if result:
                logger.info(f"Verification found: {verification_id}")
            else:
                logger.warning(f"Verification not found: {verification_id}")

            return result

        except Exception as e:
            logger.error(f"Error fetching verification {verification_id}: {str(e)}")
            raise Exception(f"Database error retrieving verification: {str(e)}")

    def update_verification_status(
        self, verification_id, tenant_id, new_status, updated_by_user_id
    ):
        """
        Update verification status
        """
        try:
            logger.info(
                f"Updating verification {verification_id} status to: {new_status}"
            )

            verification = EligibilityVerification.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id
            ).first()

            if not verification:
                logger.warning(f"Verification not found for update: {verification_id}")
                return None

            old_status = verification.verificationstatus
            verification.verificationstatus = new_status
            verification.currentstatus = new_status
            verification.lastmodifiedby = updated_by_user_id
            verification.lastupdateddate = datetime.now(timezone.utc)

            db.session.commit()

            logger.info(
                f"Verification {verification_id} status updated: {old_status} â†’ {new_status}"
            )
            return verification

        except Exception as e:
            logger.error(f"Error updating verification status: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error updating verification: {str(e)}")

    def get_verifications_by_practice(self, practice_id, tenant_id):
        """
        Get all verifications for a specific practice
        """
        try:
            logger.info(f"Fetching verifications for practice: {practice_id}")

            verifications = (
                EligibilityVerification.query.filter_by(
                    practiceid=practice_id, tenantid=tenant_id
                )
                .order_by(desc(EligibilityVerification.verificationid))
                .all()
            )

            logger.info(
                f"Found {len(verifications)} verifications for practice {practice_id}"
            )
            return verifications

        except Exception as e:
            logger.error(
                f"Error fetching verifications for practice {practice_id}: {str(e)}"
            )
            raise Exception(
                f"Database error retrieving practice verifications: {str(e)}"
            )

    def get_practices_for_tenant(self, tenant_id):
        """
        Get all active practices for a tenant
        """
        try:
            logger.info(f"Fetching practices for tenant: {tenant_id}")

            practices = (
                Practice.query.filter_by(tenantid=tenant_id, status="Active")
                .order_by(Practice.practicename)
                .all()
            )

            logger.info(
                f"Found {len(practices)} active practices for tenant {tenant_id}"
            )
            return practices

        except Exception as e:
            logger.error(f"Error fetching practices for tenant {tenant_id}: {str(e)}")
            raise Exception(f"Database error retrieving practices: {str(e)}")

    def get_verification_statistics(self, tenant_id, practice_id=None):
        """
        Get verification statistics for dashboard
        """
        try:
            logger.info(f"Fetching verification statistics for tenant: {tenant_id}")

            base_query = EligibilityVerification.query.filter_by(tenantid=tenant_id)

            if practice_id:
                base_query = base_query.filter_by(practiceid=practice_id)

            total_verifications = base_query.count()

            # Count by status
            status_counts = {}
            status_results = db.session.query(
                EligibilityVerification.verificationstatus,
                db.func.count(EligibilityVerification.verificationid),
            ).filter_by(tenantid=tenant_id)

            if practice_id:
                status_results = status_results.filter_by(practiceid=practice_id)

            status_results = status_results.group_by(
                EligibilityVerification.verificationstatus
            ).all()

            for status, count in status_results:
                status_counts[status or "Unknown"] = count

            logger.info(
                f"Statistics calculated: Total={total_verifications}, Status breakdown={status_counts}"
            )

            return {
                "total_verifications": total_verifications,
                "status_breakdown": status_counts,
            }

        except Exception as e:
            logger.error(f"Error fetching statistics: {str(e)}")
            raise Exception(f"Database error retrieving statistics: {str(e)}")

    # ====================================================================
    # NEW METHODS FOR FORM STRUCTURE AND VALUES
    # ====================================================================

    def get_practice_verification_fields(self, practice_id, tenant_id):
        """
        Get practice-specific verification fields with field definitions
        Returns fields grouped by section from practice_verification_field table
        """
        try:
            logger.info(f"DAO: Fetching practice fields for practice {practice_id}")

            # Query practice verification fields with field definitions
            query = (
                db.session.query(
                    PracticeVerificationField.section,
                    # PracticeVerificationField.pdffieldlabel,
                    PracticeVerificationField.practicefieldid,
                    VerificationField.fieldname,
                    VerificationField.datatype,
                    VerificationField.fielddescription,
                    VerificationField.displayorder,
                    VerificationField.fieldid,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .filter(
                    and_(
                        PracticeVerificationField.practiceid == practice_id,
                        PracticeVerificationField.tenantid == tenant_id,
                        PracticeVerificationField.isactive,
                        VerificationField.isactive,
                    )
                )
                .order_by(
                    PracticeVerificationField.section, VerificationField.displayorder
                )
            )

            results = query.all()

            logger.info(f"DAO: Found {len(results)} practice fields")

            # Convert to list of dictionaries
            fields = []
            for row in results:
                fields.append(
                    {
                        "section": row.section,
                        # 'pdffieldlabel': row.pdffieldlabel,
                        "practicefieldid": row.practicefieldid,
                        "fieldname": row.fieldname,
                        "datatype": row.datatype,
                        "fielddescription": row.fielddescription,
                        "displayorder": row.displayorder,
                        "fieldid": row.fieldid,
                    }
                )

            return fields

        except Exception as e:
            logger.error(f"DAO: Error fetching practice fields: {str(e)}")
            raise Exception(f"Database error retrieving practice fields: {str(e)}")

    def get_verification_insplan(self, verification_id, tenant_id):
        """
        Get eligibility_verification_insplan record for a verification
        """
        try:
            logger.info(f"DAO: Fetching insplan for verification {verification_id}")

            insplan = EligibilityVerificationInsPlan.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id, isactive=True
            ).first()

            if insplan:
                logger.info(
                    f"DAO: Insplan found - iv_insplan_id: {insplan.iv_insplan_id}"
                )
            else:
                logger.warning(
                    f"DAO: No insplan found for verification {verification_id}"
                )

            return insplan

        except Exception as e:
            logger.error(f"DAO: Error fetching insplan: {str(e)}")
            raise Exception(f"Database error retrieving insplan: {str(e)}")

    def get_verification_values(self, verification_id, tenant_id):
        """
        Get all verification values for a specific verification
        Returns dictionary with practicefieldid as key and value info as value
        MODIFIED: Now includes concrete ADA columns
        """
        try:
            logger.info(
                f"DAO: Fetching verification values for verification {verification_id}"
            )

            # First get the insplan
            insplan = self.get_verification_insplan(verification_id, tenant_id)
            if not insplan:
                logger.warning("DAO: No insplan found, returning empty values")
                return {}

            # Get values using the insplan id - MODIFIED to include concrete columns
            values = EligibilityVerificationValues.query.filter_by(
                eligibility_verification_insplanid=insplan.iv_insplan_id,
                tenantid=tenant_id,
            ).all()

            logger.info(f"DAO: Found {len(values)} verification values")

            # Convert to dictionary for easy lookup - MODIFIED to include ADA data
            value_dict = {}
            for value in values:
                # Parse additional_data JSON if it exists
                additional_data_parsed = {}
                if value.additional_data:
                    try:
                        additional_data_parsed = json.loads(value.additional_data)
                        logger.info(
                            f"DAO: Parsed additional_data for field {value.practicefieldid}: {additional_data_parsed}"
                        )
                    except (json.JSONDecodeError, TypeError) as e:
                        logger.error(
                            f"DAO: Error parsing additional_data for field {value.practicefieldid}: {str(e)}"
                        )
                        additional_data_parsed = {}

                value_dict[value.practicefieldid] = {
                    "value": value.fieldvalue,
                    "verificationvalueid": value.verificationvalueid,
                    "ismanuallyentered": value.ismanuallyentered,
                    "source": value.source,
                    "datecaptured": value.datecaptured,
                    "lastupdateddate": value.lastupdateddate,
                    # ADDED: ADA-specific concrete columns
                    "adacodeid": value.adacodeid,
                    "coveragepercent": float(value.coveragepercent)
                    if value.coveragepercent
                    else None,
                    "frequency": value.frequency,
                    "age_limit": value.age_limit,
                    "deductable": value.deductable,
                    "history": value.history.isoformat() if value.history else None,
                    "history_text": value.history_text or "",
                    # "additional_data": value.additional_data or "",
                    "additional_data_parsed": additional_data_parsed,  # NEW: Add parsed version
                    "lifetime_maximum": additional_data_parsed.get(
                        "lifetimeMaximum", ""
                    ),  # NEW: Direct access
                }

            return value_dict

        except Exception as e:
            logger.error(f"DAO: Error fetching verification values: {str(e)}")
            raise Exception(f"Database error retrieving verification values: {str(e)}")

    def update_verification_values_enhanced(
        self, verification_id, tenant_id, field_values, updated_by_user_id
    ):
        try:
            logger.info(
                f"DAO: Updating verification values in SEPARATE COLUMNS for verification {verification_id}"
            )
            logger.info(f"DAO: Processing {len(field_values)} field values")

            # Get the insplan record
            insplan = self.get_verification_insplan(verification_id, tenant_id)
            if not insplan:
                logger.error(
                    f"DAO: No insplan found for verification {verification_id}"
                )
                raise Exception("No insurance plan found for this verification")

            updated_count = 0
            created_count = 0
            current_time = datetime.now(timezone.utc)  #  Define this at the top

            for practicefield_id, field_data in field_values.items():
                # Convert field_id to int if it's a string
                try:
                    field_id_int = int(practicefield_id)
                except (ValueError, TypeError):
                    logger.warning(f"Invalid field ID: {practicefield_id}, skipping")
                    continue

                logger.info(
                    f"DAO: Processing practice field {field_id_int} with data: {field_data}"
                )

                # Check if value already exists
                existing_value = EligibilityVerificationValues.query.filter_by(
                    eligibility_verification_insplanid=insplan.iv_insplan_id,
                    practicefieldid=field_id_int,
                    tenantid=tenant_id,
                ).first()

                if existing_value:
                    # Update existing record with INDIVIDUAL COLUMNS
                    record_updated = False

                    # Update fieldvalue (description) if provided
                    if "fieldvalue" in field_data:
                        new_fieldvalue = (
                            str(field_data["fieldvalue"]).strip()
                            if field_data["fieldvalue"] is not None
                            else ""
                        )
                        if existing_value.fieldvalue != new_fieldvalue:
                            existing_value.fieldvalue = new_fieldvalue
                            record_updated = True
                            logger.info(
                                f"DAO: Updated fieldvalue to '{new_fieldvalue}' for practicefieldid {field_id_int}"
                            )

                    # Update coveragepercent in SEPARATE COLUMN
                    if "coveragepercent" in field_data:
                        new_coverage = None
                        if (
                            field_data["coveragepercent"] is not None
                            and field_data["coveragepercent"] != ""
                        ):
                            try:
                                new_coverage = float(field_data["coveragepercent"])
                            except (ValueError, TypeError):
                                new_coverage = None

                        if existing_value.coveragepercent != new_coverage:
                            existing_value.coveragepercent = new_coverage
                            record_updated = True
                            logger.info(
                                f"DAO: Updated coveragepercent COLUMN to {new_coverage} for practicefieldid {field_id_int}"
                            )

                    # Update frequency in SEPARATE COLUMN
                    if "frequency" in field_data:
                        new_frequency = (
                            str(field_data["frequency"]).strip()
                            if field_data["frequency"] is not None
                            else ""
                        )
                        if existing_value.frequency != new_frequency:
                            existing_value.frequency = new_frequency
                            record_updated = True
                            logger.info(
                                f"DAO: Updated frequency COLUMN to '{new_frequency}' for practicefieldid {field_id_int}"
                            )

                    # Update age_limit in SEPARATE COLUMN
                    if "age_limit" in field_data:
                        new_age_limit = (
                            str(field_data["age_limit"]).strip()
                            if field_data["age_limit"] is not None
                            else ""
                        )
                        if existing_value.age_limit != new_age_limit:
                            existing_value.age_limit = new_age_limit
                            record_updated = True
                            logger.info(
                                f"DAO: Updated age_limit COLUMN to '{new_age_limit}' for practicefieldid {field_id_int}"
                            )

                    # Update deductable in SEPARATE COLUMN
                    if "deductable" in field_data:
                        new_deductable = (
                            str(field_data["deductable"]).strip()
                            if field_data["deductable"] is not None
                            else ""
                        )
                        if existing_value.deductable != new_deductable:
                            existing_value.deductable = new_deductable
                            record_updated = True
                            logger.info(
                                f"DAO: Updated deductable COLUMN to '{new_deductable}' for practicefieldid {field_id_int}"
                            )

                    # Update percentage in SEPARATE COLUMN
                    if "percentage" in field_data:
                        new_percentage = None
                        if (
                            field_data["percentage"] is not None
                            and field_data["percentage"] != ""
                        ):
                            try:
                                new_percentage = float(field_data["percentage"])
                            except (ValueError, TypeError):
                                new_percentage = None

                        if existing_value.percentage != new_percentage:
                            existing_value.percentage = new_percentage
                            record_updated = True
                            logger.info(
                                f"DAO: Updated percentage COLUMN to {new_percentage} for practicefieldid {field_id_int}"
                            )

                    # Update history in SEPARATE COLUMN
                    if "history" in field_data:
                        new_history = None
                        if field_data["history"] and str(field_data["history"]).strip():
                            try:
                                #  Use the datetime from module imports, not local import
                                from datetime import datetime as dt_class

                                new_history = dt_class.strptime(
                                    str(field_data["history"]).strip(), "%Y-%m-%d"
                                ).date()
                            except (ValueError, TypeError):
                                new_history = None

                        if existing_value.history != new_history:
                            existing_value.history = new_history
                            record_updated = True
                            logger.info(
                                f"DAO: Updated history COLUMN to {new_history} for practicefieldid {field_id_int}"
                            )

                    # Update tracking fields if any field was updated
                    if record_updated:
                        existing_value.lastmodifiedby = updated_by_user_id
                        existing_value.lastupdateddate = (
                            current_time  #  Use pre-defined current_time
                        )
                        existing_value.ismanuallyentered = True
                        existing_value.source = "manual"
                        updated_count += 1
                        logger.info(
                            f"DAO:  Updated existing record for practicefieldid {field_id_int} in SEPARATE COLUMNS"
                        )
                    else:
                        logger.info(
                            f"DAO: No changes needed for practicefieldid {field_id_int}"
                        )
                else:
                    # Create new value with data in SEPARATE COLUMNS
                    logger.info(
                        f"DAO: Creating NEW record for practicefieldid {field_id_int} in SEPARATE COLUMNS"
                    )

                    # Prepare the data for separate columns
                    new_fieldvalue = (
                        str(field_data.get("fieldvalue", "")).strip()
                        if field_data.get("fieldvalue") is not None
                        else ""
                    )

                    new_coveragepercent = None
                    if (
                        field_data.get("coveragepercent") is not None
                        and field_data.get("coveragepercent") != ""
                    ):
                        try:
                            new_coveragepercent = float(field_data["coveragepercent"])
                        except (ValueError, TypeError):
                            new_coveragepercent = None

                    new_frequency = (
                        str(field_data.get("frequency", "")).strip()
                        if field_data.get("frequency") is not None
                        else ""
                    )
                    new_age_limit = (
                        str(field_data.get("age_limit", "")).strip()
                        if field_data.get("age_limit") is not None
                        else ""
                    )
                    new_deductable = (
                        str(field_data.get("deductable", "")).strip()
                        if field_data.get("deductable") is not None
                        else ""
                    )

                    new_percentage = None
                    if (
                        field_data.get("percentage") is not None
                        and field_data.get("percentage") != ""
                    ):
                        try:
                            new_percentage = float(field_data["percentage"])
                        except (ValueError, TypeError):
                            new_percentage = None

                    new_history = None
                    if (
                        field_data.get("history")
                        and str(field_data.get("history")).strip()
                    ):
                        try:
                            #  Use the datetime from module imports, not local import
                            from datetime import datetime as dt_class

                            new_history = dt_class.strptime(
                                str(field_data["history"]).strip(), "%Y-%m-%d"
                            ).date()
                        except (ValueError, TypeError):
                            new_history = None

                    # Create new record with SEPARATE COLUMNS populated
                    new_value = EligibilityVerificationValues(
                        tenantid=tenant_id,
                        eligibility_verification_insplanid=insplan.iv_insplan_id,
                        practicefieldid=field_id_int,
                        # SEPARATE COLUMNS - NOT JSON
                        fieldvalue=new_fieldvalue,
                        coveragepercent=new_coveragepercent,
                        frequency=new_frequency,
                        age_limit=new_age_limit,
                        deductable=new_deductable,
                        percentage=new_percentage,
                        history=new_history,
                        history_text=field_data.get("history_text", ""),
                        # Tracking fields
                        ismanuallyentered=True,
                        source="manual",
                        datecaptured=current_time,  #  Use pre-defined current_time
                        createddate=current_time,  #  Use pre-defined current_time
                        lastupdateddate=current_time,  #  Use pre-defined current_time
                        createdby=updated_by_user_id,
                        lastmodifiedby=updated_by_user_id,
                    )

                    db.session.add(new_value)
                    created_count += 1
                    logger.info(
                        f"DAO:  Created new record for practicefieldid {field_id_int} with SEPARATE COLUMNS:"
                    )
                    logger.info(f"    - fieldvalue: '{new_fieldvalue}'")
                    logger.info(f"    - coveragepercent: {new_coveragepercent}")
                    logger.info(f"    - frequency: '{new_frequency}'")
                    logger.info(f"    - age_limit: '{new_age_limit}'")
                    logger.info(f"    - deductable: '{new_deductable}'")
                    logger.info(f"    - percentage: {new_percentage}")
                    logger.info(f"    - history: {new_history}")

            db.session.commit()
            logger.info(
                f"DAO:  SUCCESS - Updated {updated_count} and created {created_count} records with data in SEPARATE COLUMNS"
            )

            return {
                "updated": updated_count,
                "created": created_count,
                "total": len(field_values),
            }

        except Exception as e:
            logger.error(
                f"DAO:  ERROR updating verification values in separate columns: {str(e)}"
            )
            db.session.rollback()
            raise Exception(f"Database error updating verification values: {str(e)}")

    def get_practice_info(self, practice_id, tenant_id):
        """Get practice information"""
        try:
            logger.info(f"DAO: Fetching practice info for practice {practice_id}")

            practice = Practice.query.filter_by(
                practiceid=practice_id, tenantid=tenant_id
            ).first()

            if practice:
                logger.info(f"DAO: Practice found - {practice.practicename}")
            else:
                logger.warning(f"DAO: Practice {practice_id} not found")

            return practice

        except Exception as e:
            logger.error(f"DAO: Error fetching practice info: {str(e)}")
            raise Exception(f"Database error retrieving practice info: {str(e)}")

    # def _normalize_value(self, value):
    #     """
    #     Normalize values for comparison - treat None and empty string as equivalent
    #     """
    #     if value is None or value == '':
    #         return None
    #     return str(value).strip()

    # def _should_log_change(self, old_value, new_value):
    #     """
    #     Determine if a change should be logged based on normalized values
    #     """
    #     normalized_old = self._normalize_value(old_value)
    #     normalized_new = self._normalize_value(new_value)

    #     # Don't log if both are None/empty
    #     if normalized_old is None and normalized_new is None:
    #         return False

    #     # Log if values are different
    #     return normalized_old != normalized_new
    def _normalize_value(self, value):
        """
        Normalize values for comparison - treat None, empty string, and whitespace as equivalent
        """
        if value is None:
            return None

        # Convert to string and strip whitespace
        str_value = str(value).strip()

        # If it's empty after stripping, treat as None
        if (
            str_value == ""
            or str_value.lower() == "null"
            or str_value.lower() == "undefined"
        ):
            return None

        # For numeric fields, normalize the format
        try:
            float_value = float(str_value)
            # If it's a whole number, return as int to avoid decimal differences
            if float_value.is_integer():
                return str(int(float_value))
            else:
                # For decimals, round to 2 places to avoid precision issues
                return f"{float_value:.2f}".rstrip("0").rstrip(".")
        except (ValueError, TypeError):
            # Not a number, return as normalized string
            return str_value

    def _should_log_change(self, old_value, new_value):
        """
        Determine if a change should be logged based on normalized values
        """
        normalized_old = self._normalize_value(old_value)
        normalized_new = self._normalize_value(new_value)

        # Don't log if both are None/empty (this is the key fix)
        if normalized_old is None and normalized_new is None:
            return False

        # Don't log if values are the same after normalization
        if normalized_old == normalized_new:
            return False

        # Only log actual meaningful changes
        return True

    def get_verification_question_responses(self, verification_id, tenant_id):
        """
        Get all question responses for a specific verification with ADA code info
        Returns dictionary with questionid as key and response info as value
        """
        try:
            logger.info(
                f"DAO: Fetching question responses for verification {verification_id}"
            )

            # Query question responses with question details and ADA codes
            query = (
                db.session.query(
                    EligibilityVerificationQuestionResponse.questionid,
                    EligibilityVerificationQuestionResponse.responsetext,
                    EligibilityVerificationQuestionResponse.questiontext,
                    EligibilityVerificationQuestionResponse.adacodeid,
                    EligibilityVerificationQuestionResponse.code,
                    EligibilityVerificationQuestionResponse.responsedate,
                    EligibilityVerificationQuestionResponse.createddate,
                    EligibilityVerificationQuestionResponse.lastupdateddate,
                    EligibilityVerificationQuestionResponse.responseid,
                )
                .filter(
                    EligibilityVerificationQuestionResponse.verificationid
                    == verification_id,
                    EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
                    EligibilityVerificationQuestionResponse.isactive,
                )
                .order_by(EligibilityVerificationQuestionResponse.questionid)
            )

            results = query.all()
            logger.info(f"DAO: Found {len(results)} question responses")

            # Convert to dictionary for easy lookup
            response_dict = {}
            for row in results:
                response_dict[row.questionid] = {
                    "responsetext": row.responsetext,
                    "questiontext": row.questiontext,
                    "adacodeid": row.adacodeid,
                    "ada_code": row.code,
                    "responsedate": row.responsedate,
                    "createddate": row.createddate,
                    "lastupdateddate": row.lastupdateddate,
                    "responseid": row.responseid,
                }

            return response_dict

        except Exception as e:
            logger.error(f"DAO: Error fetching question responses: {str(e)}")
            raise Exception(f"Database error retrieving question responses: {str(e)}")

    # def update_question_response(self, verification_id, tenant_id, question_id, response_text, updated_by_user_id):
    #     """
    #     Update or create a question response
    #     """
    #     try:
    #         logger.info(f"DAO: Updating question response for verification {verification_id}, question {question_id}")

    #         # Check if response already exists
    #         existing_response = EligibilityVerificationQuestionResponse.query.filter_by(
    #             verificationid=verification_id,
    #             questionid=question_id,
    #             tenant_id=tenant_id
    #         ).first()

    #         current_time = datetime.now(timezone.utc)

    #         if existing_response:
    #             # Update existing response
    #             old_value = existing_response.responsetext
    #             existing_response.responsetext = response_text
    #             existing_response.lastmodifiedby = updated_by_user_id
    #             existing_response.lastupdateddate = current_time
    #             existing_response.responsedate = current_time

    #             logger.info(f"DAO: Updated existing question response {question_id}: '{old_value}' -> '{response_text}'")
    #             return existing_response, 'updated'
    #         else:
    #             # Create new response - need to get question details first
    #             question_details = db.session.query(
    #                 PracticeVerificationFieldQuestion.questiontext,
    #                 PracticeVerificationFieldQuestion.adacodeid,
    #                 AdaCodeMaster.code
    #             ).outerjoin(
    #                 AdaCodeMaster,
    #                 PracticeVerificationFieldQuestion.adacodeid == AdaCodeMaster.adacodeid
    #             ).filter(
    #                 PracticeVerificationFieldQuestion.questionid == question_id
    #             ).first()

    #             if not question_details:
    #                 raise ValueError(f"Question {question_id} not found")

    #             new_response = EligibilityVerificationQuestionResponse(
    #                 tenant_id=tenant_id,
    #                 questionid=question_id,
    #                 verificationid=verification_id,
    #                 responsetext=response_text,
    #                 questiontext=question_details.questiontext,
    #                 adacodeid=question_details.adacodeid,
    #                 code=question_details.code,
    #                 isactive=True,
    #                 responsedate=current_time,
    #                 createddate=current_time,
    #                 lastupdateddate=current_time,
    #                 createdby=updated_by_user_id,
    #                 lastmodifiedby=updated_by_user_id
    #             )

    #             db.session.add(new_response)
    #             logger.info(f"DAO: Created new question response {question_id}: '{response_text}'")
    #             return new_response, 'created'

    #     except Exception as e:
    #         logger.error(f"DAO: Error updating question response: {str(e)}")
    #         raise Exception(f"Database error updating question response: {str(e)}")

    # def get_practice_questions_with_responses(self, verification_id, tenant_id):
    #     """
    #     Get all practice questions for this verification with current responses
    #     FIXED: Get adacodeid from PracticeVerificationField and separate ADA vs Generic questions
    #     """
    #     try:
    #         logger.info(f"DAO: Fetching practice questions with responses for verification {verification_id}")

    #         # First get the practice_id from the verification
    #         verification = EligibilityVerification.query.filter_by(
    #             verificationid=verification_id,
    #             tenantid=tenant_id
    #         ).first()

    #         if not verification:
    #             logger.warning(f"Verification {verification_id} not found")
    #             return {'ada_questions': [], 'generic_questions': []}

    #         practice_id = verification.practiceid

    #         # Get all practice questions with their current responses
    #         query = db.session.query(
    #             PracticeVerificationFieldQuestion.questionid,
    #             PracticeVerificationFieldQuestion.questiontext,
    #             PracticeVerificationFieldQuestion.questionlabel,
    #             PracticeVerificationFieldQuestion.practicefieldid,
    #             PracticeVerificationField.adacodeid,  # FIXED: Get from PracticeVerificationField
    #             AdaCodeMaster.code.label('ada_code'),
    #             EligibilityVerificationQuestionResponse.responsetext,
    #             EligibilityVerificationQuestionResponse.responseid
    #         ).join(
    #             PracticeVerificationField,
    #             PracticeVerificationFieldQuestion.practicefieldid == PracticeVerificationField.practicefieldid
    #         ).outerjoin(
    #             AdaCodeMaster,
    #             PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid
    #         ).outerjoin(
    #             EligibilityVerificationQuestionResponse,
    #             and_(
    #                 PracticeVerificationFieldQuestion.questionid == EligibilityVerificationQuestionResponse.questionid,
    #                 EligibilityVerificationQuestionResponse.verificationid == verification_id,
    #                 EligibilityVerificationQuestionResponse.tenant_id == tenant_id
    #             )
    #         ).filter(
    #             PracticeVerificationField.practiceid == practice_id,
    #             PracticeVerificationField.tenantid == tenant_id,
    #             PracticeVerificationField.isactive == True,
    #             PracticeVerificationFieldQuestion.isactive == True
    #         ).order_by(
    #             PracticeVerificationFieldQuestion.questionid
    #         )

    #         results = query.all()
    #         logger.info(f"DAO: Found {len(results)} practice questions")

    #         # Separate ADA Code Questions from Generic Questions
    #         ada_questions = []
    #         generic_questions = []

    #         for row in results:
    #             question_data = {
    #                 'questionid': row.questionid,
    #                 'questiontext': row.questiontext,
    #                 'questionlabel': row.questionlabel,
    #                 'practicefieldid': row.practicefieldid,
    #                 'adacodeid': row.adacodeid,
    #                 'ada_code': row.ada_code,
    #                 'current_response': row.responsetext or '',
    #                 'responseid': row.responseid
    #             }

    #             # Separate based on whether adacodeid exists
    #             if row.adacodeid:
    #                 ada_questions.append(question_data)
    #             else:
    #                 generic_questions.append(question_data)

    #         logger.info(f"DAO: Separated into {len(ada_questions)} ADA questions and {len(generic_questions)} generic questions")

    #         return {
    #             'ada_questions': ada_questions,
    #             'generic_questions': generic_questions
    #         }

    #     except Exception as e:
    #         logger.error(f"DAO: Error fetching practice questions: {str(e)}")
    #         raise Exception(f"Database error retrieving practice questions: {str(e)}")
    def get_practice_questions_with_responses(self, verification_id, tenant_id):
        """
        Get all practice questions for this verification with current responses
        ENHANCED: Now includes source information for questions
        """
        try:
            logger.info(
                f"DAO: Fetching practice questions with responses for verification {verification_id}"
            )

            # First get the practice_id from the verification
            verification = EligibilityVerification.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id
            ).first()

            if not verification:
                logger.warning(f"Verification {verification_id} not found")
                return {"ada_questions": [], "generic_questions": []}

            practice_id = verification.practiceid

            # Get all practice questions with their current responses INCLUDING source
            query = (
                db.session.query(
                    PracticeVerificationFieldQuestion.questionid,
                    PracticeVerificationFieldQuestion.questiontext,
                    PracticeVerificationFieldQuestion.questionlabel,
                    PracticeVerificationFieldQuestion.practicefieldid,
                    PracticeVerificationField.adacodeid,
                    AdaCodeMaster.code.label("ada_code"),
                    EligibilityVerificationQuestionResponse.responsetext,
                    EligibilityVerificationQuestionResponse.responseid,
                    EligibilityVerificationQuestionResponse.source.label(
                        "response_source"
                    ),  # NEW: Include source
                )
                .join(
                    PracticeVerificationField,
                    PracticeVerificationFieldQuestion.practicefieldid
                    == PracticeVerificationField.practicefieldid,
                )
                .outerjoin(
                    AdaCodeMaster,
                    PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                )
                .outerjoin(
                    EligibilityVerificationQuestionResponse,
                    and_(
                        PracticeVerificationFieldQuestion.questionid
                        == EligibilityVerificationQuestionResponse.questionid,
                        EligibilityVerificationQuestionResponse.verificationid
                        == verification_id,
                        EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
                    ),
                )
                .filter(
                    PracticeVerificationField.practiceid == practice_id,
                    PracticeVerificationField.tenantid == tenant_id,
                    PracticeVerificationField.isactive,
                    PracticeVerificationFieldQuestion.isactive,
                )
                .order_by(PracticeVerificationFieldQuestion.questionid)
            )

            results = query.all()
            logger.info(f"DAO: Found {len(results)} practice questions")

            # Separate ADA Code Questions from Generic Questions
            ada_questions = []
            generic_questions = []

            for row in results:
                question_data = {
                    "questionid": row.questionid,
                    "questiontext": row.questiontext,
                    "questionlabel": row.questionlabel,
                    "practicefieldid": row.practicefieldid,
                    "adacodeid": row.adacodeid,
                    "ada_code": row.ada_code,
                    "current_response": row.responsetext or "",
                    "responseid": row.responseid,
                    "source": row.response_source
                    or "manual",  # NEW: Include source with default
                }

                # Separate based on whether adacodeid exists
                if row.adacodeid:
                    ada_questions.append(question_data)
                else:
                    generic_questions.append(question_data)

            logger.info(
                f"DAO: Separated into {len(ada_questions)} ADA questions and {len(generic_questions)} generic questions"
            )

            return {
                "ada_questions": ada_questions,
                "generic_questions": generic_questions,
            }

        except Exception as e:
            logger.error(f"DAO: Error fetching practice questions: {str(e)}")
            raise Exception(f"Database error retrieving practice questions: {str(e)}")

    # UPDATE: Enhanced question response saving with source
    def update_question_response(
        self,
        verification_id,
        tenant_id,
        question_id,
        response_text,
        updated_by_user_id,
        source="manual",
    ):
        """
        Update or create a question response
        ENHANCED: Now includes source tracking
        """
        try:
            logger.info(
                f"DAO: Updating question response for verification {verification_id}, question {question_id}"
            )

            # Check if response already exists
            existing_response = EligibilityVerificationQuestionResponse.query.filter_by(
                verificationid=verification_id,
                questionid=question_id,
                tenant_id=tenant_id,
            ).first()

            current_time = datetime.now(timezone.utc)

            if existing_response:
                # Update existing response
                old_value = existing_response.responsetext
                old_source = existing_response.source
                existing_response.responsetext = response_text
                existing_response.source = source  # NEW: Update source
                existing_response.lastmodifiedby = updated_by_user_id
                existing_response.lastupdateddate = current_time
                existing_response.responsedate = current_time

                logger.info(
                    f"DAO: Updated existing question response {question_id}: '{old_value}' -> '{response_text}' (source: {old_source} -> {source})"
                )
                return existing_response, "updated"
            else:
                # Create new response - need to get question details first
                question_details = (
                    db.session.query(
                        PracticeVerificationFieldQuestion.questiontext,
                        PracticeVerificationFieldQuestion.practicefieldid,
                        PracticeVerificationField.adacodeid,
                        AdaCodeMaster.code,
                    )
                    .join(
                        PracticeVerificationField,
                        PracticeVerificationFieldQuestion.practicefieldid
                        == PracticeVerificationField.practicefieldid,
                    )
                    .outerjoin(
                        AdaCodeMaster,
                        PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                    )
                    .filter(PracticeVerificationFieldQuestion.questionid == question_id)
                    .first()
                )

                if not question_details:
                    raise ValueError(f"Question {question_id} not found")

                new_response = EligibilityVerificationQuestionResponse(
                    tenant_id=tenant_id,
                    questionid=question_id,
                    verificationid=verification_id,
                    responsetext=response_text,
                    questiontext=question_details.questiontext,
                    adacodeid=question_details.adacodeid,
                    code=question_details.code,
                    source=source,  # NEW: Set source
                    isactive=True,
                    responsedate=current_time,
                    createddate=current_time,
                    lastupdateddate=current_time,
                    createdby=updated_by_user_id,
                    lastmodifiedby=updated_by_user_id,
                )

                db.session.add(new_response)
                logger.info(
                    f"DAO: Created new question response {question_id}: '{response_text}' (source: {source})"
                )
                return new_response, "created"

        except Exception as e:
            logger.error(f"DAO: Error updating question response: {str(e)}")
            raise Exception(f"Database error updating question response: {str(e)}")

    def update_verification_values_with_tracking(
        self, verification_id, tenant_id, field_values, updated_by_user_id
    ):
        """
        ENHANCED: Save form field values AND question responses WITH unified change tracking
        """
        try:
            logger.info(
                f"DAO: Updating verification values with ENHANCED tracking for verification {verification_id}"
            )
            logger.info(f"DAO: Processing {len(field_values)} field values")

            # Get the insplan record
            insplan = self.get_verification_insplan(verification_id, tenant_id)
            if not insplan:
                logger.error(
                    f"DAO: No insplan found for verification {verification_id}"
                )
                raise Exception("No insurance plan found for this verification")

            updated_count = 0
            created_count = 0
            changelog_count = 0
            question_updated_count = 0
            question_created_count = 0
            current_time = datetime.now(timezone.utc)

            # Separate regular fields from question responses
            regular_fields = {}
            question_responses = {}

            for field_id, field_data in field_values.items():
                if str(field_id).startswith("question"):
                    # Extract question ID from field name like "question1" -> 1
                    try:
                        question_id = int(str(field_id).replace("question", ""))
                        question_responses[question_id] = field_data
                        logger.info(
                            f"DAO: Identified question response for question {question_id}"
                        )
                    except (ValueError, TypeError):
                        logger.warning(
                            f"Invalid question field ID: {field_id}, skipping"
                        )
                        continue
                else:
                    # Regular field processing (existing logic)
                    try:
                        field_id_int = int(field_id)
                    except (ValueError, TypeError):
                        logger.warning(f"Invalid field ID: {field_id}, skipping")
                        continue

                    if isinstance(field_data, dict):
                        regular_fields[field_id_int] = field_data
                    else:
                        regular_fields[field_id_int] = {
                            "fieldvalue": str(field_data).strip()
                            if field_data is not None
                            else ""
                        }

            # Process regular fields (existing logic)
            if regular_fields:
                for practicefield_id, field_data in regular_fields.items():
                    existing_value = EligibilityVerificationValues.query.filter_by(
                        eligibility_verification_insplanid=insplan.iv_insplan_id,
                        practicefieldid=practicefield_id,
                        tenantid=tenant_id,
                    ).first()

                    if existing_value:
                        # Update existing record with change tracking (existing logic)
                        record_updated = False
                        changes_to_log = []

                        # Track fieldvalue changes
                        if "fieldvalue" in field_data:
                            new_fieldvalue = (
                                str(field_data["fieldvalue"]).strip()
                                if field_data["fieldvalue"] is not None
                                else ""
                            )
                            if self._should_log_change(
                                existing_value.fieldvalue, new_fieldvalue
                            ):
                                changes_to_log.append(
                                    {
                                        "field_name": "fieldvalue",
                                        "old_value": existing_value.fieldvalue,
                                        "new_value": new_fieldvalue,
                                    }
                                )
                                existing_value.fieldvalue = new_fieldvalue
                                record_updated = True

                        # Track other ADA-specific changes (existing logic for coveragepercent, frequency, etc.)
                        for ada_field in [
                            "coveragepercent",
                            "frequency",
                            "age_limit",
                            "deductable",
                            "percentage",
                            "history",
                            "history_text",
                            "additional_data",
                        ]:
                            if ada_field in field_data:
                                old_val = getattr(existing_value, ada_field, None)
                                new_val = field_data[ada_field]

                                if ada_field in ["coveragepercent", "percentage"]:
                                    new_val = (
                                        float(new_val)
                                        if new_val not in [None, "", "null"]
                                        else None
                                    )
                                elif ada_field == "history":
                                    if new_val and str(new_val).strip():
                                        try:
                                            new_val = datetime.strptime(
                                                str(new_val).strip(), "%Y-%m-%d"
                                            ).date()
                                        except (ValueError, TypeError):
                                            new_val = None
                                    else:
                                        new_val = None
                                # Around line 704, add this elif condition:
                                elif ada_field == "history_text":
                                    new_val = (
                                        str(field_data.get("history_text", "")).strip()
                                        if field_data.get("history_text") is not None
                                        else ""
                                    )
                                elif ada_field == "additional_data":
                                    new_val = (
                                        str(
                                            field_data.get("additional_data", "")
                                        ).strip()
                                        if field_data.get("additional_data") is not None
                                        else ""
                                    )
                                else:
                                    new_val = (
                                        str(new_val).strip()
                                        if new_val is not None
                                        else ""
                                    )

                                if self._should_log_change(old_val, new_val):
                                    changes_to_log.append(
                                        {
                                            "field_name": ada_field,
                                            "old_value": str(old_val)
                                            if old_val is not None
                                            else None,
                                            "new_value": str(new_val)
                                            if new_val is not None
                                            else None,
                                        }
                                    )
                                    setattr(existing_value, ada_field, new_val)
                                    record_updated = True

                        if record_updated:
                            existing_value.lastmodifiedby = updated_by_user_id
                            existing_value.lastupdateddate = current_time
                            existing_value.ismanuallyentered = True
                            existing_value.source = (
                                "manual"  # Set source to manual for UI updates
                            )
                            updated_count += 1

                            # Create changelog entries for each changed field
                            for change in changes_to_log:
                                self._create_changelog_entry_enhanced(
                                    tenant_id=tenant_id,
                                    verification_value_id=existing_value.verificationvalueid,
                                    practicefield_id=practicefield_id,
                                    field_name=change["field_name"],
                                    old_value=change["old_value"],
                                    new_value=change["new_value"],
                                    changed_by_user_id=updated_by_user_id,
                                    ev_question_response_id=None,  # NULL for regular fields
                                )
                                changelog_count += 1
                    else:
                        # Create new regular field record (existing logic)
                        new_value = EligibilityVerificationValues(
                            tenantid=tenant_id,
                            eligibility_verification_insplanid=insplan.iv_insplan_id,
                            practicefieldid=practicefield_id,
                            fieldvalue=field_data.get("fieldvalue", ""),
                            coveragepercent=float(field_data.get("coveragepercent"))
                            if field_data.get("coveragepercent")
                            not in [None, "", "null"]
                            else None,
                            frequency=field_data.get("frequency", ""),
                            age_limit=field_data.get("age_limit", ""),
                            deductable=field_data.get("deductable", ""),
                            percentage=float(field_data.get("percentage"))
                            if field_data.get("percentage") not in [None, "", "null"]
                            else None,
                            history=datetime.strptime(
                                str(field_data.get("history")).strip(), "%Y-%m-%d"
                            ).date()
                            if field_data.get("history")
                            and str(field_data.get("history")).strip()
                            else None,
                            # Around line 760, in the new record creation, add:
                            history_text=str(field_data.get("history_text", "")).strip()
                            if field_data.get("history_text") is not None
                            else "",
                            additional_data=str(
                                field_data.get("aditional_data", "").strip()
                            )
                            if field_data.get("additional_data") is not None
                            else "",
                            ismanuallyentered=True,
                            source="manual",  # Set source as manual for new UI entries
                            datecaptured=current_time,
                            createddate=current_time,
                            lastupdateddate=current_time,
                            createdby=updated_by_user_id,
                            lastmodifiedby=updated_by_user_id,
                        )
                        db.session.add(new_value)
                        db.session.flush()
                        created_count += 1

            # ENHANCED: Process question responses
            if question_responses:
                for question_id, response_text in question_responses.items():
                    # Get question details INCLUDING the practice field ID
                    question_details = (
                        db.session.query(
                            PracticeVerificationFieldQuestion.questiontext,
                            PracticeVerificationFieldQuestion.practicefieldid,
                            PracticeVerificationField.adacodeid,
                            AdaCodeMaster.code,
                        )
                        .join(
                            PracticeVerificationField,
                            PracticeVerificationFieldQuestion.practicefieldid
                            == PracticeVerificationField.practicefieldid,
                        )
                        .outerjoin(
                            AdaCodeMaster,
                            PracticeVerificationField.adacodeid
                            == AdaCodeMaster.adacodeid,
                        )
                        .filter(
                            PracticeVerificationFieldQuestion.questionid == question_id
                        )
                        .first()
                    )

                    if not question_details:
                        logger.warning(
                            f"DAO: Question {question_id} not found, skipping"
                        )
                        continue

                    # Check if response already exists
                    existing_response = (
                        EligibilityVerificationQuestionResponse.query.filter_by(
                            verificationid=verification_id,
                            questionid=question_id,
                            tenant_id=tenant_id,
                        ).first()
                    )

                    clean_response = (
                        str(response_text).strip() if response_text is not None else ""
                    )

                    if existing_response:
                        # Update existing question response with change tracking
                        if self._should_log_change(
                            existing_response.responsetext, clean_response
                        ):
                            old_value = existing_response.responsetext
                            existing_response.responsetext = clean_response
                            existing_response.source = (
                                "manual"  # Set source as manual for UI updates
                            )
                            existing_response.lastmodifiedby = updated_by_user_id
                            existing_response.lastupdateddate = current_time
                            existing_response.responsedate = current_time
                            question_updated_count += 1

                            # Create changelog entry with proper field ID
                            self._create_changelog_entry_enhanced(
                                tenant_id=tenant_id,
                                verification_value_id=None,  # NULL for questions
                                practicefield_id=question_details.practicefieldid,  # Use actual field ID
                                field_name="question_response",
                                old_value=old_value,
                                new_value=clean_response,
                                changed_by_user_id=updated_by_user_id,
                                ev_question_response_id=existing_response.responseid,
                            )
                            changelog_count += 1
                            logger.info(
                                f"DAO: Updated question {question_id} (field {question_details.practicefieldid}): '{old_value}' -> '{clean_response}'"
                            )
                    else:
                        # Create new question response
                        new_response = EligibilityVerificationQuestionResponse(
                            tenant_id=tenant_id,
                            questionid=question_id,
                            verificationid=verification_id,
                            responsetext=clean_response,
                            questiontext=question_details.questiontext,
                            adacodeid=question_details.adacodeid,
                            code=question_details.code,
                            source="manual",  # Set source as manual for new UI entries
                            isactive=True,
                            responsedate=current_time,
                            createddate=current_time,
                            lastupdateddate=current_time,
                            createdby=updated_by_user_id,
                            lastmodifiedby=updated_by_user_id,
                        )
                        db.session.add(new_response)
                        db.session.flush()  # Get the responseid
                        question_created_count += 1

                        # Create changelog entry for new question response with proper field ID
                        if clean_response:  # Only log if response is not empty
                            self._create_changelog_entry_enhanced(
                                tenant_id=tenant_id,
                                verification_value_id=None,  # NULL for questions
                                practicefield_id=question_details.practicefieldid,  # Use actual field ID
                                field_name="question_response",
                                old_value=None,
                                new_value=clean_response,
                                changed_by_user_id=updated_by_user_id,
                                ev_question_response_id=new_response.responseid,
                            )
                            changelog_count += 1
                            logger.info(
                                f"DAO: Created question {question_id} (field {question_details.practicefieldid}): '{clean_response}'"
                            )

            db.session.commit()
            logger.info(
                f"DAO: SUCCESS - Updated {updated_count} fields, created {created_count} fields, updated {question_updated_count} questions, created {question_created_count} questions, logged {changelog_count} changes"
            )

            return {
                "updated": updated_count,
                "created": created_count,
                "question_updated": question_updated_count,
                "question_created": question_created_count,
                "changelog_entries": changelog_count,
                "total": len(field_values),
            }

        except Exception as e:
            logger.error(
                f"DAO: ERROR updating verification values with enhanced tracking: {str(e)}"
            )
            db.session.rollback()
            raise Exception(f"Database error updating verification values: {str(e)}")

    def _create_changelog_entry_enhanced(
        self,
        tenant_id,
        verification_value_id,
        practicefield_id,
        field_name,
        old_value,
        new_value,
        changed_by_user_id,
        ev_question_response_id=None,
    ):
        """
        ENHANCED: Create changelog entry that can handle both field changes AND question changes
        """
        try:
            # Ensure fieldid is not NULL for questions - use practicefield_id
            if ev_question_response_id and not practicefield_id:
                logger.error(
                    f"DAO: Cannot create changelog for question {ev_question_response_id} without practice field ID"
                )
                raise ValueError(
                    "Question responses must have a practice field ID for changelog"
                )

            changelog_entry = EligibilityVerificationValueChangelog(
                tenantid=tenant_id,
                verificationvalueid=verification_value_id,  # NULL for questions
                fieldid=practicefield_id,  # This should NOT be NULL for questions
                oldvalue=str(old_value) if old_value is not None else None,
                newvalue=str(new_value) if new_value is not None else None,
                changedby=changed_by_user_id,
                changedate=datetime.now(timezone.utc),
                createddate=datetime.now(timezone.utc),
                lastupdateddate=datetime.now(timezone.utc),
                createdby=changed_by_user_id,
                lastmodifiedby=changed_by_user_id,
                ev_question_response_id=ev_question_response_id,  # For question responses
            )

            db.session.add(changelog_entry)

            change_type = "question" if ev_question_response_id else "field"
            logger.info(
                f"DAO: Created changelog entry for {change_type} {practicefield_id}: {old_value} -> {new_value}"
            )
            return changelog_entry

        except Exception as e:
            logger.error(f"DAO: Error creating enhanced changelog entry: {str(e)}")
            raise Exception(f"Database error creating changelog entry: {str(e)}")

    # def get_field_change_history(self, verification_id, tenant_id, practicefield_id=None, question_id=None):
    #     """
    #     FIXED: Get change history for SPECIFIC field or question only, not all changes
    #     """
    #     try:
    #         logger.info(f"DAO: Fetching change history for verification {verification_id}, field {practicefield_id}, question {question_id}")

    #         # First get the insplan
    #         insplan = self.get_verification_insplan(verification_id, tenant_id)
    #         if not insplan:
    #             logger.warning(f"DAO: No insplan found for verification {verification_id}")
    #             return []

    #         # CASE 1: Get history for a specific question
    #         if question_id:
    #             logger.info(f"DAO: Fetching history for specific question {question_id}")

    #             question_changes_query = db.session.query(
    #                 EligibilityVerificationValueChangelog.trackerid,
    #                 EligibilityVerificationValueChangelog.fieldid,
    #                 EligibilityVerificationValueChangelog.oldvalue,
    #                 EligibilityVerificationValueChangelog.newvalue,
    #                 EligibilityVerificationValueChangelog.changedby,
    #                 EligibilityVerificationValueChangelog.changedate,
    #                 db.case(
    #                     (PracticeVerificationField.practice_field_description.isnot(None),
    #                     PracticeVerificationField.practice_field_description),
    #                     (VerificationField.fieldname.isnot(None),
    #                     VerificationField.fieldname),
    #                     else_=db.func.concat('Field ID ', PracticeVerificationField.practicefieldid)
    #                 ).label('field_label'),
    #                 VerificationField.fieldname.label('base_field_name'),
    #                 User.username.label('changed_by_username'),
    #                 db.literal('question').label('change_type'),
    #                 EligibilityVerificationQuestionResponse.questiontext.label('question_text')
    #             ).join(
    #                 EligibilityVerificationQuestionResponse,
    #                 EligibilityVerificationValueChangelog.ev_question_response_id == EligibilityVerificationQuestionResponse.responseid
    #             ).join(
    #                 User,
    #                 EligibilityVerificationValueChangelog.changedby == User.user_id
    #             ).filter(
    #                 EligibilityVerificationQuestionResponse.verificationid == verification_id,
    #                 EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
    #                 EligibilityVerificationQuestionResponse.questionid == question_id,  # FIXED: Only this question
    #                 EligibilityVerificationValueChangelog.ev_question_response_id.isnot(None)
    #             ).order_by(
    #                 desc(EligibilityVerificationValueChangelog.changedate)
    #             )

    #             results = question_changes_query.all()
    #             logger.info(f"DAO: Found {len(results)} changes for question {question_id}")

    #         # CASE 2: Get history for a specific field
    #         elif practicefield_id:
    #             logger.info(f"DAO: Fetching history for specific field {practicefield_id}")

    #             # Get verification values for this specific field
    #             value_ids_query = db.session.query(EligibilityVerificationValues.verificationvalueid).filter_by(
    #                 eligibility_verification_insplanid=insplan.iv_insplan_id,
    #                 tenantid=tenant_id,
    #                 practicefieldid=practicefield_id  # FIXED: Only this specific field
    #             )

    #             value_ids = [row[0] for row in value_ids_query.all()]

    #             if not value_ids:
    #                 logger.info(f"DAO: No verification values found for field {practicefield_id}")
    #                 return []

    #             # Get field changes for this specific field only
    #             field_changes_query = db.session.query(
    #                 EligibilityVerificationValueChangelog.trackerid,
    #                 EligibilityVerificationValueChangelog.fieldid,
    #                 EligibilityVerificationValueChangelog.oldvalue,
    #                 EligibilityVerificationValueChangelog.newvalue,
    #                 EligibilityVerificationValueChangelog.changedby,
    #                 EligibilityVerificationValueChangelog.changedate,
    #                 db.func.coalesce(
    #                     PracticeVerificationField.practice_field_description,
    #                     VerificationField.fieldname,
    #                     db.func.concat('Field ', PracticeVerificationField.practicefieldid)
    #                 ).label('field_label'),
    #                 VerificationField.fieldname.label('base_field_name'),
    #                 User.username.label('changed_by_username'),
    #                 db.literal('field').label('change_type'),
    #                 db.literal(None).label('question_text')
    #             ).join(
    #                 PracticeVerificationField,
    #                 EligibilityVerificationValueChangelog.fieldid == PracticeVerificationField.practicefieldid
    #             ).join(
    #                 VerificationField,
    #                 PracticeVerificationField.fieldid == VerificationField.fieldid
    #             ).join(
    #                 User,
    #                 EligibilityVerificationValueChangelog.changedby == User.user_id
    #             ).filter(
    #                 EligibilityVerificationValueChangelog.verificationvalueid.in_(value_ids),
    #                 EligibilityVerificationValueChangelog.fieldid == practicefield_id,  # FIXED: Only this field
    #                 EligibilityVerificationValueChangelog.ev_question_response_id.is_(None)  # Only field changes
    #             ).order_by(
    #                 desc(EligibilityVerificationValueChangelog.changedate)
    #             )

    #             results = field_changes_query.all()
    #             logger.info(f"DAO: Found {len(results)} changes for field {practicefield_id}")

    #         # CASE 3: Get ALL changes (for global history)
    #         else:
    #             logger.info(f"DAO: Fetching ALL changes for verification {verification_id}")

    #             # Get all verification values for this insplan
    #             value_ids_query = db.session.query(EligibilityVerificationValues.verificationvalueid).filter_by(
    #                 eligibility_verification_insplanid=insplan.iv_insplan_id,
    #                 tenantid=tenant_id
    #             )

    #             value_ids = [row[0] for row in value_ids_query.all()]

    #             # Get all field changes
    #             field_changes_query = db.session.query(
    #                 EligibilityVerificationValueChangelog.trackerid,
    #                 EligibilityVerificationValueChangelog.fieldid,
    #                 EligibilityVerificationValueChangelog.oldvalue,
    #                 EligibilityVerificationValueChangelog.newvalue,
    #                 EligibilityVerificationValueChangelog.changedby,
    #                 EligibilityVerificationValueChangelog.changedate,
    #                 db.func.coalesce(
    #                     PracticeVerificationField.practice_field_description,
    #                     VerificationField.fieldname,
    #                     db.func.concat('Field ', PracticeVerificationField.practicefieldid)
    #                 ).label('field_label'),
    #                 VerificationField.fieldname.label('base_field_name'),
    #                 User.username.label('changed_by_username'),
    #                 db.literal('field').label('change_type'),
    #                 db.literal(None).label('question_text')
    #             ).join(
    #                 PracticeVerificationField,
    #                 EligibilityVerificationValueChangelog.fieldid == PracticeVerificationField.practicefieldid
    #             ).join(
    #                 VerificationField,
    #                 PracticeVerificationField.fieldid == VerificationField.fieldid
    #             ).join(
    #                 User,
    #                 EligibilityVerificationValueChangelog.changedby == User.user_id
    #             ).filter(
    #                 EligibilityVerificationValueChangelog.verificationvalueid.in_(value_ids),
    #                 EligibilityVerificationValueChangelog.ev_question_response_id.is_(None)  # Only field changes
    #             )

    #             # Get all question changes
    #             question_changes_query = db.session.query(
    #                 EligibilityVerificationValueChangelog.trackerid,
    #                 EligibilityVerificationValueChangelog.fieldid,
    #                 EligibilityVerificationValueChangelog.oldvalue,
    #                 EligibilityVerificationValueChangelog.newvalue,
    #                 EligibilityVerificationValueChangelog.changedby,
    #                 EligibilityVerificationValueChangelog.changedate,
    #                 db.literal('Question Response').label('field_label'),
    #                 EligibilityVerificationQuestionResponse.questiontext.label('base_field_name'),
    #                 User.username.label('changed_by_username'),
    #                 db.literal('question').label('change_type'),
    #                 EligibilityVerificationQuestionResponse.questiontext.label('question_text')
    #             ).join(
    #                 EligibilityVerificationQuestionResponse,
    #                 EligibilityVerificationValueChangelog.ev_question_response_id == EligibilityVerificationQuestionResponse.responseid
    #             ).join(
    #                 User,
    #                 EligibilityVerificationValueChangelog.changedby == User.user_id
    #             ).filter(
    #                 EligibilityVerificationQuestionResponse.verificationid == verification_id,
    #                 EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
    #                 EligibilityVerificationValueChangelog.ev_question_response_id.isnot(None)  # Only question changes
    #             )

    #             # Union all changes and order by date
    #             combined_query = field_changes_query.union_all(question_changes_query).order_by(
    #                 desc(EligibilityVerificationValueChangelog.changedate)
    #             )

    #             results = combined_query.all()
    #             logger.info(f"DAO: Found {len(results)} total changes for verification")

    #         # Format results
    #         formatted_results = []
    #         for row in results:
    #             formatted_results.append({
    #                 'trackerid': row.trackerid,
    #                 'fieldid': row.fieldid,
    #                 'field_label': row.question_text if row.change_type == 'question' else (row.field_label or row.base_field_name or f"Field {row.fieldid}"),
    #                 'old_value': row.oldvalue,
    #                 'new_value': row.newvalue,
    #                 'changed_by': row.changedby,
    #                 'changed_by_username': row.changed_by_username,
    #                 'change_date': row.changedate.isoformat() if row.changedate else None,
    #                 'change_type': row.change_type  # 'field' or 'question'
    #             })

    #         return formatted_results

    #     except Exception as e:
    #         logger.error(f"DAO: Error fetching field change history: {str(e)}")
    #         raise Exception(f"Database error retrieving change history: {str(e)}")
    def get_field_change_history(
        self, verification_id, tenant_id, practicefield_id=None, question_id=None
    ):
        """
        FIXED: Get change history for SPECIFIC field or question only, not all changes
        """
        try:
            logger.info(
                f"DAO: Fetching change history for verification {verification_id}, field {practicefield_id}, question {question_id}"
            )

            # First get the insplan
            insplan = self.get_verification_insplan(verification_id, tenant_id)
            if not insplan:
                logger.warning(
                    f"DAO: No insplan found for verification {verification_id}"
                )
                return []

            # CASE 1: Get history for a specific question
            if question_id:
                logger.info(
                    f"DAO: Fetching history for specific question {question_id}"
                )

                # FIXED: Proper joins to avoid Cartesian product
                question_changes_query = (
                    db.session.query(
                        EligibilityVerificationValueChangelog.trackerid,
                        EligibilityVerificationValueChangelog.fieldid,
                        EligibilityVerificationValueChangelog.oldvalue,
                        EligibilityVerificationValueChangelog.newvalue,
                        EligibilityVerificationValueChangelog.changedby,
                        EligibilityVerificationValueChangelog.changedate,
                        EligibilityVerificationQuestionResponse.questiontext.label(
                            "field_label"
                        ),
                        EligibilityVerificationQuestionResponse.questiontext.label(
                            "base_field_name"
                        ),
                        User.username.label("changed_by_username"),
                        db.literal("question").label("change_type"),
                        EligibilityVerificationQuestionResponse.questiontext.label(
                            "question_text"
                        ),
                    )
                    .join(
                        # FIXED: Proper join condition
                        EligibilityVerificationQuestionResponse,
                        EligibilityVerificationValueChangelog.ev_question_response_id
                        == EligibilityVerificationQuestionResponse.responseid,
                    )
                    .join(
                        # FIXED: Join User properly
                        User,
                        EligibilityVerificationValueChangelog.changedby == User.user_id,
                    )
                    .filter(
                        # FIXED: Filter by specific question and verification
                        EligibilityVerificationQuestionResponse.verificationid
                        == verification_id,
                        EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
                        EligibilityVerificationQuestionResponse.questionid
                        == question_id,  # FIXED: Only this question
                        EligibilityVerificationValueChangelog.ev_question_response_id.isnot(
                            None
                        ),
                    )
                    .order_by(desc(EligibilityVerificationValueChangelog.changedate))
                )

                results = question_changes_query.all()
                logger.info(
                    f"DAO: Found {len(results)} changes for question {question_id}"
                )

            # CASE 2: Get history for a specific field
            elif practicefield_id:
                logger.info(
                    f"DAO: Fetching history for specific field {practicefield_id}"
                )

                # Get verification values for this specific field
                value_ids_query = db.session.query(
                    EligibilityVerificationValues.verificationvalueid
                ).filter_by(
                    eligibility_verification_insplanid=insplan.iv_insplan_id,
                    tenantid=tenant_id,
                    practicefieldid=practicefield_id,  # FIXED: Only this specific field
                )

                value_ids = [row[0] for row in value_ids_query.all()]

                if not value_ids:
                    logger.info(
                        f"DAO: No verification values found for field {practicefield_id}"
                    )
                    return []

                # Get field changes for this specific field only
                field_changes_query = (
                    db.session.query(
                        EligibilityVerificationValueChangelog.trackerid,
                        EligibilityVerificationValueChangelog.fieldid,
                        EligibilityVerificationValueChangelog.oldvalue,
                        EligibilityVerificationValueChangelog.newvalue,
                        EligibilityVerificationValueChangelog.changedby,
                        EligibilityVerificationValueChangelog.changedate,
                        db.func.coalesce(
                            PracticeVerificationField.practice_field_description,
                            VerificationField.fieldname,
                            db.func.concat(
                                "Field ", PracticeVerificationField.practicefieldid
                            ),
                        ).label("field_label"),
                        VerificationField.fieldname.label("base_field_name"),
                        User.username.label("changed_by_username"),
                        db.literal("field").label("change_type"),
                        db.literal(None).label("question_text"),
                    )
                    .join(
                        PracticeVerificationField,
                        EligibilityVerificationValueChangelog.fieldid
                        == PracticeVerificationField.practicefieldid,
                    )
                    .join(
                        VerificationField,
                        PracticeVerificationField.fieldid == VerificationField.fieldid,
                    )
                    .join(
                        User,
                        EligibilityVerificationValueChangelog.changedby == User.user_id,
                    )
                    .filter(
                        EligibilityVerificationValueChangelog.verificationvalueid.in_(
                            value_ids
                        ),
                        EligibilityVerificationValueChangelog.fieldid
                        == practicefield_id,  # FIXED: Only this field
                        EligibilityVerificationValueChangelog.ev_question_response_id.is_(
                            None
                        ),  # Only field changes
                    )
                    .order_by(desc(EligibilityVerificationValueChangelog.changedate))
                )

                results = field_changes_query.all()
                logger.info(
                    f"DAO: Found {len(results)} changes for field {practicefield_id}"
                )

            # CASE 3: Get ALL changes (for global history)
            else:
                logger.info(
                    f"DAO: Fetching ALL changes for verification {verification_id}"
                )

                # Get all verification values for this insplan
                value_ids_query = db.session.query(
                    EligibilityVerificationValues.verificationvalueid
                ).filter_by(
                    eligibility_verification_insplanid=insplan.iv_insplan_id,
                    tenantid=tenant_id,
                )

                value_ids = [row[0] for row in value_ids_query.all()]

                # Get all field changes
                field_changes_query = (
                    db.session.query(
                        EligibilityVerificationValueChangelog.trackerid,
                        EligibilityVerificationValueChangelog.fieldid,
                        EligibilityVerificationValueChangelog.oldvalue,
                        EligibilityVerificationValueChangelog.newvalue,
                        EligibilityVerificationValueChangelog.changedby,
                        EligibilityVerificationValueChangelog.changedate,
                        db.func.coalesce(
                            PracticeVerificationField.practice_field_description,
                            VerificationField.fieldname,
                            db.func.concat(
                                "Field ", PracticeVerificationField.practicefieldid
                            ),
                        ).label("field_label"),
                        VerificationField.fieldname.label("base_field_name"),
                        User.username.label("changed_by_username"),
                        db.literal("field").label("change_type"),
                        db.literal(None).label("question_text"),
                    )
                    .join(
                        PracticeVerificationField,
                        EligibilityVerificationValueChangelog.fieldid
                        == PracticeVerificationField.practicefieldid,
                    )
                    .join(
                        VerificationField,
                        PracticeVerificationField.fieldid == VerificationField.fieldid,
                    )
                    .join(
                        User,
                        EligibilityVerificationValueChangelog.changedby == User.user_id,
                    )
                    .filter(
                        EligibilityVerificationValueChangelog.verificationvalueid.in_(
                            value_ids
                        ),
                        EligibilityVerificationValueChangelog.ev_question_response_id.is_(
                            None
                        ),  # Only field changes
                    )
                )

                # Get all question changes
                question_changes_query = (
                    db.session.query(
                        EligibilityVerificationValueChangelog.trackerid,
                        EligibilityVerificationValueChangelog.fieldid,
                        EligibilityVerificationValueChangelog.oldvalue,
                        EligibilityVerificationValueChangelog.newvalue,
                        EligibilityVerificationValueChangelog.changedby,
                        EligibilityVerificationValueChangelog.changedate,
                        db.literal("Question Response").label("field_label"),
                        EligibilityVerificationQuestionResponse.questiontext.label(
                            "base_field_name"
                        ),
                        User.username.label("changed_by_username"),
                        db.literal("question").label("change_type"),
                        EligibilityVerificationQuestionResponse.questiontext.label(
                            "question_text"
                        ),
                    )
                    .join(
                        EligibilityVerificationQuestionResponse,
                        EligibilityVerificationValueChangelog.ev_question_response_id
                        == EligibilityVerificationQuestionResponse.responseid,
                    )
                    .join(
                        User,
                        EligibilityVerificationValueChangelog.changedby == User.user_id,
                    )
                    .filter(
                        EligibilityVerificationQuestionResponse.verificationid
                        == verification_id,
                        EligibilityVerificationQuestionResponse.tenant_id == tenant_id,
                        EligibilityVerificationValueChangelog.ev_question_response_id.isnot(
                            None
                        ),  # Only question changes
                    )
                )

                # Union all changes and order by date
                combined_query = field_changes_query.union_all(
                    question_changes_query
                ).order_by(desc(EligibilityVerificationValueChangelog.changedate))

                results = combined_query.all()
                logger.info(f"DAO: Found {len(results)} total changes for verification")

            # Format results
            formatted_results = []
            for row in results:
                formatted_results.append(
                    {
                        "trackerid": row.trackerid,
                        "fieldid": row.fieldid,
                        "field_label": row.question_text
                        if row.change_type == "question"
                        else (
                            row.field_label
                            or row.base_field_name
                            or f"Field {row.fieldid}"
                        ),
                        "old_value": row.oldvalue,
                        "new_value": row.newvalue,
                        "changed_by": row.changedby,
                        "changed_by_username": row.changed_by_username,
                        "change_date": row.changedate.isoformat()
                        if row.changedate
                        else None,
                        "change_type": row.change_type,  # 'field' or 'question'
                    }
                )

            return formatted_results

        except Exception as e:
            logger.error(f"DAO: Error fetching field change history: {str(e)}")
            raise Exception(f"Database error retrieving change history: {str(e)}")

    def get_verifications_by_patient(
        self,
        patient_id,
        tenant_id,
        practice_id=None,
        status=None,
        search_term=None,
        page=1,
        per_page=20,
        current_user=None,
    ):
        """
        Get all eligibility verification records for a specific patient with role-based access control
        Modified to allow viewing of closed records by all users
        """
        try:
            logger.info(
                f"DAO: Fetching EV records for patient {patient_id}, user: {current_user.username if current_user else 'unknown'}"
            )

            # Base query
            query = db.session.query(EligibilityVerification).filter(
                and_(
                    EligibilityVerification.patient_id == patient_id,
                    EligibilityVerification.tenantid == tenant_id,
                )
            )

            # MODIFIED: Role-based access control - allow viewing closed records
            if current_user:
                employee = (
                    db.session.query(Employee)
                    .filter_by(user_id=current_user.user_id)
                    .first()
                )
                logger.info(
                    f"DAO: Current user {current_user.username} (user_id: {current_user.user_id}), employee found: {employee.emp_id if employee else 'None'}"
                )
                logger.info(f"DAO: User role: {current_user.user_role}")

                if (
                    current_user.user_role
                    in ["Night Shift Executive", "Day Shift Executive"]
                    and employee
                ):
                    # For executives:
                    # - Can see ALL closed/completed records from anyone (view-only)
                    # - Can see their own records (any status) - for editing InProgress records

                    # Own records (any status) - for editing access
                    own_records = or_(
                        EligibilityVerification.assignedto == employee.emp_id,
                        EligibilityVerification.currentowner == employee.emp_id,
                    )

                    # ALL closed records (regardless of ownership) - for viewing
                    closed_records = EligibilityVerification.currentstatus.in_(
                        [
                            "Closed",
                            "closed",
                            "QC Sign Off",
                            "Ready For QC",
                            "QC Review in Progress",
                            "QC Reject",
                            "Completed",
                            "completed",
                        ]
                    )

                    # Apply the filter: own records OR any closed records
                    query = query.filter(
                        or_(
                            own_records,  # Their own records (any status) - for editing
                            closed_records,  # Anyone's closed records - for viewing
                        )
                    )

                    logger.info(
                        f"DAO: Executive access - employee {employee.emp_id} can see own records (any status) and ALL closed records from anyone"
                    )

                elif current_user.user_role in ["Night Shift Lead", "Quality Control"]:
                    if practice_id:
                        query = query.filter(
                            EligibilityVerification.practiceid == practice_id
                        )
                    logger.info("DAO: Lead/QC access - showing practice records")
                # Admins: no additional filter (can see all records)

            # Additional filters
            if practice_id:
                query = query.filter(EligibilityVerification.practiceid == practice_id)

            if status and status != "all":
                query = query.filter(EligibilityVerification.currentstatus == status)

            if search_term:
                search_pattern = f"%{search_term}%"
                query = query.filter(
                    or_(
                        EligibilityVerification.summaryfirstname.ilike(search_pattern),
                        EligibilityVerification.summarylastname.ilike(search_pattern),
                        EligibilityVerification.summarycarrier.ilike(search_pattern),
                    )
                )

            total_count = query.count()
            logger.info(f"DAO: Query count before pagination: {total_count}")

            query = (
                query.order_by(EligibilityVerification.verificationid.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
            verifications = query.all()

            logger.info(
                f"DAO: Found {len(verifications)} EV records for patient {patient_id}"
            )

            # Debug: Log the records found
            for v in verifications:
                logger.info(
                    f"DAO: Record {v.verificationid}: status='{v.currentstatus}', assignedto={v.assignedto}, currentowner={v.currentowner}"
                )
                if employee:
                    is_own = (
                        v.assignedto == employee.emp_id
                        or v.currentowner == employee.emp_id
                    )
                    is_closed = v.currentstatus.lower() in [
                        "closed",
                        "qc sign off",
                        "ready for qc",
                        "qc review in progress",
                        "qc reject",
                        "completed",
                    ]
                    logger.info(f"DAO: ^^ is_own: {is_own}, is_closed: {is_closed}")

            return {
                "verifications": verifications,
                "total_count": total_count,
                "page": page,
                "per_page": per_page,
                "total_pages": (total_count + per_page - 1) // per_page,
            }

        except Exception as e:
            logger.error(
                f"DAO: Error fetching EV records for patient {patient_id}: {str(e)}"
            )
            raise Exception(f"Database error retrieving verifications: {str(e)}")

    def get_patient_inprogress_verification(
        self,
        patient_id,
        tenant_id,
        current_user,
        practice_id=None,
        insurance_provider_id=None,
    ):
        """
        Get any existing InProgress verification for a patient
        ENHANCED: Now supports filtering by practice_id and insurance_provider_id
        """
        try:
            logger.info(f"DAO: Checking for InProgress EV for patient {patient_id}")
            logger.info(
                f"DAO: Filters - practice_id: {practice_id}, insurance_provider_id: {insurance_provider_id}"
            )

            # Build base query
            query = db.session.query(EligibilityVerification).filter(
                and_(
                    EligibilityVerification.patient_id == patient_id,
                    EligibilityVerification.tenantid == tenant_id,
                    EligibilityVerification.verificationstatus.in_(
                        ["InProgress", "In Progress", "Open", "Pending", "QC Reject"]
                    ),
                )
            )

            # Add practice_id filter if provided
            if practice_id:
                logger.info(f"DAO: Filtering by practice_id: {practice_id}")
                query = query.filter(EligibilityVerification.practiceid == practice_id)

            # Add insurance_provider_id filter if provided
            if insurance_provider_id:
                logger.info(
                    f"DAO: Filtering by insurance_provider_id: {insurance_provider_id}"
                )
                query = query.filter(
                    EligibilityVerification.insuranceproviderid == insurance_provider_id
                )

            # Get the verification
            verification = query.order_by(
                EligibilityVerification.verificationid.desc()
            ).first()

            if verification and current_user:
                employee = (
                    db.session.query(Employee)
                    .filter_by(user_id=current_user.user_id)
                    .first()
                )

                # Determine if user is the owner
                is_owner = False
                if employee:
                    is_owner = (
                        verification.assignedto == employee.emp_id
                        or verification.currentowner == employee.emp_id
                    )

                logger.info(
                    f"DAO: Found InProgress EV {verification.verificationid} for patient {patient_id}"
                )
                logger.info(
                    f"DAO: EV details - practice: {verification.practiceid}, provider: {verification.insuranceproviderid}, carrier: {verification.summarycarrier}"
                )
                logger.info(f"DAO: User is owner: {is_owner}")

            elif verification:
                logger.info(
                    f"DAO: Found InProgress EV {verification.verificationid} for patient {patient_id}"
                )
                logger.info(
                    f"DAO: EV details - practice: {verification.practiceid}, provider: {verification.insuranceproviderid}, carrier: {verification.summarycarrier}"
                )
            else:
                logger.info(
                    f"DAO: No InProgress EV found for patient {patient_id} with provided filters"
                )

            return verification

        except Exception as e:
            logger.error(
                f"DAO: Error checking InProgress EV for patient {patient_id}: {str(e)}"
            )
            raise Exception(
                f"Database error checking InProgress verification: {str(e)}"
            )

    def save_field_comment(
        self,
        verification_id,
        field_id,
        comment,
        user_id,
        tenant_id,
        current_field_value=None,
        comment_field=None,
    ):
        """
        FIXED: Save a comment using the new comments table - handles both regular fields and questions
        """
        try:
            logger.info(
                f"DAO: Saving comment for verification {verification_id}, field {field_id}"
            )

            # Handle question responses
            if str(field_id).startswith("question"):
                try:
                    question_id = int(str(field_id).replace("question", ""))

                    # FIXED: Use correct model and field names
                    from models.eligibility_verification_questions_response import (
                        EligibilityVerificationQuestionResponse,
                    )

                    # Find or create question response record using CORRECT field name
                    question_response = EligibilityVerificationQuestionResponse.query.filter_by(
                        questionid=question_id,
                        verificationid=verification_id,  # FIXED: Use verificationid not verification_id
                    ).first()

                    if not question_response:
                        # Create a question response record if it doesn't exist
                        question_response = EligibilityVerificationQuestionResponse(
                            questionid=question_id,
                            verificationid=verification_id,  # FIXED: Use verificationid not verification_id
                            responsetext=current_field_value or "",
                            tenant_id=tenant_id,
                            createdby=user_id,
                            lastmodifiedby=user_id,
                        )
                        db.session.add(question_response)
                        db.session.flush()

                    # Create comment for question using CORRECT field name
                    comment_record = EligibilityVerificationComments(
                        question_response_id=question_response.responseid,  # FIXED: Use responseid not response_id
                        comments=comment,
                        tenant_id=tenant_id,
                        createdby=user_id,
                        lastmodifiedby=user_id,
                    )

                    db.session.add(comment_record)
                    db.session.commit()

                    logger.info(
                        f"Question comment saved successfully: comment_id={comment_record.comment_id}"
                    )
                    return comment_record

                except ValueError:
                    logger.error(f"Invalid question ID format: {field_id}")
                    return None

            # Handle regular fields (existing logic remains the same)
            actual_field_id = field_id
            extracted_field_type = None

            if "_" in str(field_id):
                parts = str(field_id).split("_", 1)
                if len(parts) == 2:
                    try:
                        actual_field_id = int(parts[0])
                        extracted_field_type = parts[1]
                    except ValueError:
                        logger.error(f"Invalid field ID format: {field_id}")
                        return None
            else:
                try:
                    actual_field_id = int(field_id)
                except ValueError:
                    logger.error(f"Cannot convert field_id to integer: {field_id}")
                    return None

            # Find or create verification value record
            verification_value_record = EligibilityVerificationValues.query.filter_by(
                practicefieldid=actual_field_id,
                eligibility_verification_insplanid=verification_id,
            ).first()

            if not verification_value_record:
                logger.info(
                    f"Creating verification value record for field {actual_field_id}"
                )
                verification_value_record = EligibilityVerificationValues(
                    eligibility_verification_insplanid=verification_id,
                    practicefieldid=actual_field_id,
                    fieldvalue=current_field_value or "",
                    ismanuallyentered=True,
                    source="Manual Entry",
                )
                db.session.add(verification_value_record)
                db.session.flush()

            # Determine comment field name
            final_comment_field = comment_field or extracted_field_type

            # Create comment for field
            comment_record = EligibilityVerificationComments(
                eligibility_verification_value_id=verification_value_record.verificationvalueid,
                comments=comment,
                comment_field_name=final_comment_field,
                tenant_id=tenant_id,
                createdby=user_id,
                lastmodifiedby=user_id,
            )

            db.session.add(comment_record)
            db.session.commit()

            logger.info(
                f"Field comment saved successfully: comment_id={comment_record.comment_id}"
            )
            return comment_record

        except Exception as e:
            db.session.rollback()
            logger.error(f"DAO error saving field comment: {str(e)}")
            return None

    # def get_field_comments(self, verification_id, field_id=None):
    #     """
    #     FIXED: Get comments using the new comments table - handles questions and regular fields
    #     """
    #     try:
    #         # FIXED: Import correct model
    #         from models.eligibility_verification_questions_response import EligibilityVerificationQuestionResponse

    #         # Base query for field comments
    #         field_comments_query = db.session.query(
    #             EligibilityVerificationComments,
    #             User.username.label('created_by_name')
    #         ).join(
    #             User, EligibilityVerificationComments.createdby == User.user_id
    #         ).join(
    #             EligibilityVerificationValues,
    #             EligibilityVerificationComments.eligibility_verification_value_id == EligibilityVerificationValues.verificationvalueid
    #         ).filter(
    #             EligibilityVerificationValues.eligibility_verification_insplanid == verification_id
    #         )

    #         # Base query for question comments using CORRECT field name
    #         question_comments_query = db.session.query(
    #             EligibilityVerificationComments,
    #             User.username.label('created_by_name')
    #         ).join(
    #             User, EligibilityVerificationComments.createdby == User.user_id
    #         ).join(
    #             EligibilityVerificationQuestionResponse,
    #             EligibilityVerificationComments.question_response_id == EligibilityVerificationQuestionResponse.responseid  # FIXED: Use responseid
    #         ).filter(
    #             EligibilityVerificationQuestionResponse.verificationid == verification_id  # FIXED: Use verificationid
    #         )

    #         if field_id:
    #             # Filter by specific field
    #             if str(field_id).startswith('question'):
    #                 # Question field
    #                 try:
    #                     question_id = int(str(field_id).replace('question', ''))
    #                     question_comments_query = question_comments_query.filter(
    #                         EligibilityVerificationQuestionResponse.questionid == question_id
    #                     )
    #                     # Only get question comments for this specific question
    #                     field_comments_query = field_comments_query.filter(False)  # No field comments
    #                 except ValueError:
    #                     logger.error(f"Invalid question field ID: {field_id}")
    #                     return []
    #             elif '_' in str(field_id):
    #                 # Sub-field ID
    #                 parts = str(field_id).split('_', 1)
    #                 try:
    #                     base_field_id = int(parts[0])
    #                     comment_field_type = parts[1]
    #                     field_comments_query = field_comments_query.filter(
    #                         EligibilityVerificationValues.practicefieldid == base_field_id,
    #                         EligibilityVerificationComments.comment_field_name == comment_field_type
    #                     )
    #                     # Only get field comments for this specific sub-field
    #                     question_comments_query = question_comments_query.filter(False)  # No question comments
    #                 except ValueError:
    #                     logger.error(f"Invalid sub-field ID: {field_id}")
    #                     return []
    #             else:
    #                 # Regular field ID
    #                 try:
    #                     field_id_int = int(field_id)
    #                     field_comments_query = field_comments_query.filter(
    #                         EligibilityVerificationValues.practicefieldid == field_id_int
    #                     )
    #                     # Only get field comments for this specific field
    #                     question_comments_query = question_comments_query.filter(False)  # No question comments
    #                 except ValueError:
    #                     logger.error(f"Invalid field ID: {field_id}")
    #                     return []

    #         # Execute queries
    #         field_comments = field_comments_query.all()
    #         question_comments = question_comments_query.all()

    #         # Combine and format results
    #         result = []

    #         # Process field comments
    #         for comment, created_by_name in field_comments:
    #             # Get the related verification value to find the field ID
    #             verification_value = EligibilityVerificationValues.query.get(comment.eligibility_verification_value_id)
    #             field_identifier = verification_value.practicefieldid if verification_value else 'unknown'

    #             if comment.comment_field_name:
    #                 field_identifier = f"{field_identifier}_{comment.comment_field_name}"

    #             result.append({
    #                 'comment_id': comment.comment_id,
    #                 'field_id': field_identifier,
    #                 'field_name': f'Field {field_identifier}',
    #                 'comment': comment.comments,
    #                 'comment_field': comment.comment_field_name,
    #                 'created_date': comment.createddate.isoformat() if comment.createddate else None,
    #                 'created_by': created_by_name,
    #                 'is_question': False
    #             })

    #         # Process question comments using CORRECT field names
    #         for comment, created_by_name in question_comments:
    #             # Get the related question response to find the question ID
    #             question_response = EligibilityVerificationQuestionResponse.query.get(comment.question_response_id)
    #             question_id = question_response.questionid if question_response else 'unknown'
    #             field_identifier = f"question{question_id}"

    #             result.append({
    #                 'comment_id': comment.comment_id,
    #                 'field_id': field_identifier,
    #                 'field_name': f'Question {question_id}',
    #                 'comment': comment.comments,
    #                 'comment_field': None,
    #                 'created_date': comment.createddate.isoformat() if comment.createddate else None,
    #                 'created_by': created_by_name,
    #                 'is_question': True
    #             })

    #         # Sort by creation date (newest first)
    #         result.sort(key=lambda x: x['created_date'] or '', reverse=True)

    #         logger.info(f"DAO: Retrieved {len(result)} comments for verification {verification_id}")
    #         return result

    #     except Exception as e:
    #         logger.error(f"DAO error retrieving field comments: {str(e)}")
    #         return []
    # Enhanced method for eligibility_verification_dao.py
    # REPLACE the existing get_field_comments method with this enhanced version

    def get_field_comments(self, verification_id, field_id=None):
        """
        ENHANCED: Get comments using the new comments table with PROPER FIELD NAMES
        """
        try:
            # Base query for field comments with ENHANCED field name resolution
            field_comments_query = (
                db.session.query(
                    EligibilityVerificationComments,
                    User.username.label("created_by_name"),
                    # ENHANCED: Get proper field names from practice verification fields
                    func.coalesce(
                        PracticeVerificationField.practice_field_description,
                        VerificationField.fieldname,
                        func.concat(
                            "Field ", EligibilityVerificationValues.practicefieldid
                        ),
                    ).label("field_name"),
                    EligibilityVerificationValues.practicefieldid.label(
                        "practice_field_id"
                    ),
                    # ENHANCED: Get ADA code information
                    AdaCodeMaster.code.label("ada_code"),
                )
                .join(User, EligibilityVerificationComments.createdby == User.user_id)
                .join(
                    EligibilityVerificationValues,
                    EligibilityVerificationComments.eligibility_verification_value_id
                    == EligibilityVerificationValues.verificationvalueid,
                )
                .join(
                    PracticeVerificationField,
                    EligibilityVerificationValues.practicefieldid
                    == PracticeVerificationField.practicefieldid,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .outerjoin(
                    AdaCodeMaster,
                    PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                )
                .filter(
                    EligibilityVerificationValues.eligibility_verification_insplanid
                    == verification_id
                )
            )

            # Base query for question comments with ENHANCED question name resolution
            question_comments_query = (
                db.session.query(
                    EligibilityVerificationComments,
                    User.username.label("created_by_name"),
                    # ENHANCED: Use actual question text instead of generic "Question X"
                    EligibilityVerificationQuestionResponse.questiontext.label(
                        "field_name"
                    ),
                    EligibilityVerificationQuestionResponse.questionid.label(
                        "practice_field_id"
                    ),
                    # ENHANCED: Get related ADA code for questions
                    AdaCodeMaster.code.label("ada_code"),
                )
                .join(User, EligibilityVerificationComments.createdby == User.user_id)
                .join(
                    EligibilityVerificationQuestionResponse,
                    EligibilityVerificationComments.question_response_id
                    == EligibilityVerificationQuestionResponse.responseid,
                )
                .outerjoin(
                    # ENHANCED: Join to get ADA code info for questions
                    PracticeVerificationFieldQuestion,
                    EligibilityVerificationQuestionResponse.questionid
                    == PracticeVerificationFieldQuestion.questionid,
                )
                .outerjoin(
                    PracticeVerificationField,
                    PracticeVerificationFieldQuestion.practicefieldid
                    == PracticeVerificationField.practicefieldid,
                )
                .outerjoin(
                    AdaCodeMaster,
                    PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                )
                .filter(
                    EligibilityVerificationQuestionResponse.verificationid
                    == verification_id
                )
            )

            if field_id:
                # Filter by specific field
                if str(field_id).startswith("question"):
                    # Question field
                    try:
                        question_id = int(str(field_id).replace("question", ""))
                        question_comments_query = question_comments_query.filter(
                            EligibilityVerificationQuestionResponse.questionid
                            == question_id
                        )
                        # Only get question comments for this specific question
                        field_comments_query = field_comments_query.filter(
                            False
                        )  # No field comments
                    except ValueError:
                        logger.error(f"Invalid question field ID: {field_id}")
                        return []
                elif "_" in str(field_id):
                    # Sub-field ID
                    parts = str(field_id).split("_", 1)
                    try:
                        base_field_id = int(parts[0])
                        comment_field_type = parts[1]
                        field_comments_query = field_comments_query.filter(
                            EligibilityVerificationValues.practicefieldid
                            == base_field_id,
                            EligibilityVerificationComments.comment_field_name
                            == comment_field_type,
                        )
                        # Only get field comments for this specific sub-field
                        question_comments_query = question_comments_query.filter(
                            False
                        )  # No question comments
                    except ValueError:
                        logger.error(f"Invalid sub-field ID: {field_id}")
                        return []
                else:
                    # Regular field ID
                    try:
                        field_id_int = int(field_id)
                        field_comments_query = field_comments_query.filter(
                            EligibilityVerificationValues.practicefieldid
                            == field_id_int
                        )
                        # Only get field comments for this specific field
                        question_comments_query = question_comments_query.filter(
                            False
                        )  # No question comments
                    except ValueError:
                        logger.error(f"Invalid field ID: {field_id}")
                        return []

            # Execute queries
            field_comments = field_comments_query.all()
            question_comments = question_comments_query.all()

            # Combine and format results with ENHANCED field names
            result = []

            # Process field comments with ENHANCED naming
            for (
                comment,
                created_by_name,
                field_name,
                practice_field_id,
                ada_code,
            ) in field_comments:
                # Create proper field identifier
                field_identifier = str(practice_field_id)
                if comment.comment_field_name:
                    field_identifier = (
                        f"{practice_field_id}_{comment.comment_field_name}"
                    )

                # ENHANCED: Create descriptive field name
                display_name = field_name
                if ada_code:
                    display_name = f"{ada_code} - {field_name}"
                if comment.comment_field_name:
                    display_name = (
                        f"{display_name} ({comment.comment_field_name.title()})"
                    )

                result.append(
                    {
                        "comment_id": comment.comment_id,
                        "field_id": field_identifier,
                        "field_name": display_name,  # ENHANCED: Proper descriptive name
                        "comment": comment.comments,
                        "comment_field": comment.comment_field_name,
                        "created_date": comment.createddate.isoformat()
                        if comment.createddate
                        else None,
                        "created_by": created_by_name,
                        "is_question": False,
                    }
                )

            # Process question comments with ENHANCED naming
            for (
                comment,
                created_by_name,
                question_text,
                question_id,
                ada_code,
            ) in question_comments:
                field_identifier = f"question{question_id}"

                # ENHANCED: Use actual question text instead of generic "Question X"
                display_name = question_text
                if ada_code:
                    display_name = f"{ada_code} - {question_text}"

                result.append(
                    {
                        "comment_id": comment.comment_id,
                        "field_id": field_identifier,
                        "field_name": display_name,  # ENHANCED: Actual question text
                        "comment": comment.comments,
                        "comment_field": None,
                        "created_date": comment.createddate.isoformat()
                        if comment.createddate
                        else None,
                        "created_by": created_by_name,
                        "is_question": True,
                    }
                )

            # Sort by creation date (newest first)
            result.sort(key=lambda x: x["created_date"] or "", reverse=True)

            logger.info(
                f"DAO: Retrieved {len(result)} comments with ENHANCED field names for verification {verification_id}"
            )
            return result

        except Exception as e:
            logger.error(
                f"DAO error retrieving field comments with enhanced names: {str(e)}"
            )
            return []

    def update_field_comment(self, comment_id, new_comment, user_id):
        """Update an existing comment using the new comments table"""
        try:
            comment_record = EligibilityVerificationComments.query.get(comment_id)

            if not comment_record:
                logger.warning(f"Comment with comment_id {comment_id} not found")
                return None

            comment_record.comments = new_comment
            comment_record.lastmodifiedby = user_id
            comment_record.lastupdateddate = datetime.now(timezone.utc)

            db.session.commit()

            logger.info(
                f"DAO: Comment updated successfully for comment ID: {comment_id}"
            )
            return comment_record

        except Exception as e:
            db.session.rollback()
            logger.error(f"DAO error updating comment: {str(e)}")
            return None

    def delete_field_comment(self, comment_id, user_id):
        """Delete a comment using the new comments table"""
        try:
            comment_record = EligibilityVerificationComments.query.get(comment_id)

            if not comment_record:
                logger.warning(f"Comment with comment_id {comment_id} not found")
                return None

            # Hard delete the comment record
            db.session.delete(comment_record)
            db.session.commit()

            logger.info(
                f"DAO: Comment deleted successfully for comment ID: {comment_id}"
            )
            return True

        except Exception as e:
            db.session.rollback()
            logger.error(f"DAO error deleting comment: {str(e)}")
            return None

    def get_comment_by_id(self, comment_id):
        """Get comment entry by comment ID for permission checking"""
        try:
            comment = EligibilityVerificationComments.query.get(comment_id)
            if not comment:
                return None

            return {
                "comment_id": comment.comment_id,
                "created_by": comment.createdby,
                "verification_value_id": comment.eligibility_verification_value_id,
                "question_response_id": comment.question_response_id,
                "comments": comment.comments,
                "comment_field_name": comment.comment_field_name,
            }
        except Exception as e:
            logger.error(f"DAO error getting comment by ID: {str(e)}")
            return None

    # Add these methods to your eligibility_verification_dao.py

    def get_assignment_history(self, verification_id, tenant_id):
        """
        Get assignment history for a specific verification record
        """
        try:
            logger.info(
                f"DAO: Fetching assignment history for verification {verification_id}"
            )

            # Import the UserAssignment model
            from models.user_assignment import UserAssignment

            # Create aliases for joins
            assigned_by_emp = aliased(Employee)

            # Query assignment history with employee details
            query = (
                db.session.query(
                    UserAssignment.assignmentid,
                    UserAssignment.assignmentdate,
                    UserAssignment.assignedto,
                    UserAssignment.assignedby,
                    UserAssignment.previousassignedto,
                    # Assigned TO employee details
                    Employee.username.label("assigned_to_name"),
                    # Assigned BY employee details
                    assigned_by_emp.username.label("assigned_by_name"),
                )
                .join(
                    # Join for assigned TO employee
                    Employee,
                    UserAssignment.assignedto == Employee.emp_id,
                )
                .join(
                    # Join for assigned BY employee
                    assigned_by_emp,
                    UserAssignment.assignedby == assigned_by_emp.emp_id,
                )
                .filter(
                    UserAssignment.verificationid == verification_id,
                    UserAssignment.tenantid == tenant_id,
                )
                .order_by(UserAssignment.assignmentdate.desc())
            )

            results = query.all()

            # Format results
            assignment_history = []
            for row in results:
                assignment_history.append(
                    {
                        "assignmentid": row.assignmentid,
                        "assignmentdate": row.assignmentdate.isoformat()
                        if row.assignmentdate
                        else None,
                        "assignedto": row.assignedto,
                        "assignedby": row.assignedby,
                        "assigned_to_name": row.assigned_to_name,
                        "assigned_by_name": row.assigned_by_name,
                        "previousassignedto": row.previousassignedto,
                    }
                )

            logger.info(
                f"DAO: Found {len(assignment_history)} assignment history entries"
            )
            return assignment_history

        except Exception as e:
            logger.error(f"DAO: Error fetching assignment history: {str(e)}")
            raise Exception(f"Database error retrieving assignment history: {str(e)}")

    def qc_reject_and_reassign(
        self,
        verification_id,
        tenant_id,
        assigned_to_emp_id,
        assigned_by_emp_id,
        current_user_id,
    ):
        """
        QC Reject a verification and reassign to another user
        """
        try:
            logger.info(
                f"DAO: QC Rejecting verification {verification_id} and reassigning to employee {assigned_to_emp_id}"
            )

            # Import the UserAssignment model
            from models.user_assignment import UserAssignment

            # Get current verification
            verification = EligibilityVerification.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id
            ).first()

            if not verification:
                logger.warning(f"DAO: Verification {verification_id} not found")
                return None

            # Get current assignee (for previousassignedto)
            current_assignee = verification.currentowner

            # 1. Update verification status and assignment
            verification.verificationstatus = "QC Reject"
            verification.currentstatus = "QC Reject"
            verification.currentowner = assigned_to_emp_id
            verification.assignedto = assigned_to_emp_id
            verification.assignedby = assigned_by_emp_id
            verification.assigneddate = datetime.now(timezone.utc)
            verification.lastmodifiedby = current_user_id
            verification.lastupdateddate = datetime.now(timezone.utc)

            # 2. Create assignment history record
            new_assignment = UserAssignment(
                tenantid=tenant_id,
                assignedto=assigned_to_emp_id,
                assignedby=assigned_by_emp_id,
                verificationid=verification_id,
                previousassignedto=current_assignee,
                assignmentdate=datetime.now(timezone.utc),
                createdby=current_user_id,
                lastmodifiedby=current_user_id,
            )

            db.session.add(new_assignment)
            db.session.commit()

            # Get assigned user details for response
            assigned_employee = Employee.query.get(assigned_to_emp_id)
            assigned_user_name = (
                assigned_employee.username if assigned_employee else "Unknown"
            )

            logger.info(
                f"DAO: Successfully QC rejected verification {verification_id} and assigned to {assigned_user_name}"
            )

            return {
                "verification": verification,
                "assignment": new_assignment,
                "assigned_to_name": assigned_user_name,
            }

        except Exception as e:
            logger.error(f"DAO: Error in QC reject and reassign: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error in QC reject and reassign: {str(e)}")

    def mark_verification_in_progress(
        self, verification_id, tenant_id, current_user_id
    ):
        """
        Mark verification as In Progress when the newly assigned user opens it
        """
        try:
            logger.info(f"DAO: Marking verification {verification_id} as In Progress")

            # Get verification
            verification = EligibilityVerification.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id
            ).first()

            if not verification:
                logger.warning(f"DAO: Verification {verification_id} not found")
                return None

            # Only update if current status is "QC Reject"
            if verification.verificationstatus == "QC Reject":
                verification.verificationstatus = "In Progress"
                verification.currentstatus = "In Progress"
                verification.lastmodifiedby = current_user_id
                verification.lastupdateddate = datetime.now(timezone.utc)

                db.session.commit()

                logger.info(
                    f"DAO: Marked verification {verification_id} as In Progress"
                )
                return verification
            else:
                logger.info(
                    f"DAO: Verification {verification_id} status is {verification.verificationstatus}, no update needed"
                )
                return verification

        except Exception as e:
            logger.error(f"DAO: Error marking verification in progress: {str(e)}")
            db.session.rollback()
            raise Exception(
                f"Database error marking verification in progress: {str(e)}"
            )

    def get_employee_by_user_id(self, user_id, tenant_id):
        """
        Get employee record by user_id
        """
        try:
            logger.info(f"DAO: Getting employee record for user {user_id}")

            employee = Employee.query.filter_by(
                user_id=user_id, tenant_id=tenant_id, is_active=True
            ).first()

            if employee:
                logger.info(f"DAO: Found employee {employee.emp_id} for user {user_id}")
            else:
                logger.warning(f"DAO: No employee found for user {user_id}")

            return employee

        except Exception as e:
            logger.error(f"DAO: Error getting employee by user_id: {str(e)}")
            raise Exception(f"Database error getting employee: {str(e)}")

    def get_verification_field_values_by_sections(
        self, verification_id, tenant_id, target_sections
    ):
        """
        Get verification field values filtered by specific sections
        Only returns values from Patient Information and Insurance Plan sections
        Uses your actual ORM models: EligibilityVerificationValues, EligibilityVerificationInsPlan, PracticeVerificationField
        """
        try:
            logger.info(
                f"DAO: Fetching field values for verification {verification_id}, sections: {target_sections}"
            )

            # Import your actual models
            # from models.eligibility_verification_values import EligibilityVerificationValues
            # from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
            # from models.practice_verification_field import PracticeVerificationField
            # from models.verification_field import VerificationField

            # Query to get field values with section information using your actual models
            query = (
                db.session.query(
                    EligibilityVerificationValues.verificationvalueid,
                    EligibilityVerificationValues.practicefieldid,
                    EligibilityVerificationValues.fieldvalue,
                    EligibilityVerificationValues.ismanuallyentered,
                    EligibilityVerificationValues.source,
                    EligibilityVerificationValues.datecaptured,
                    PracticeVerificationField.section,
                    VerificationField.fieldname,
                    VerificationField.datatype,
                    PracticeVerificationField.adacodeid,
                )
                .join(
                    EligibilityVerificationInsPlan,
                    EligibilityVerificationValues.eligibility_verification_insplanid
                    == EligibilityVerificationInsPlan.iv_insplan_id,
                )
                .join(
                    PracticeVerificationField,
                    EligibilityVerificationValues.practicefieldid
                    == PracticeVerificationField.practicefieldid,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .filter(
                    and_(
                        EligibilityVerificationInsPlan.verificationid
                        == verification_id,
                        EligibilityVerificationInsPlan.tenantid == tenant_id,
                        EligibilityVerificationInsPlan.isactive,
                        PracticeVerificationField.isactive,
                        PracticeVerificationField.section.in_(
                            target_sections
                        ),  # Filter by target sections
                    )
                )
                .order_by(
                    PracticeVerificationField.section, VerificationField.displayorder
                )
            )

            field_values = query.all()

            logger.info(
                f"DAO: Found {len(field_values)} field values from sections {target_sections}"
            )

            # Convert to list of dictionaries for easier handling
            result = []
            for row in field_values:
                # Only include fields that have actual values (not empty/null)
                if row.fieldvalue and str(row.fieldvalue).strip():
                    result.append(
                        {
                            "verificationvalueid": row.verificationvalueid,
                            "practicefieldid": row.practicefieldid,
                            "section": row.section,
                            "fieldname": row.fieldname,
                            "datatype": row.datatype,
                            "fieldvalue": row.fieldvalue,
                            "ismanuallyentered": row.ismanuallyentered,
                            "source": row.source,
                            "datecaptured": row.datecaptured,
                            "adacodeid": row.adacodeid,
                        }
                    )

            logger.info(f"DAO: Returning {len(result)} field values with actual data")
            return result

        except Exception as e:
            logger.error(f"DAO: Error fetching field values by sections: {str(e)}")
            raise Exception(f"Database error retrieving field values: {str(e)}")

    def populate_selective_verification_values(
        self,
        new_verification_id,
        iv_insplan_id,
        original_field_values,
        tenant_id,
        updated_by_user_id,
    ):
        """
        Populate selective field values in the new verification
        Only updates fields that were present in the original verification's target sections
        Uses your actual EligibilityVerificationValues model
        """
        try:
            logger.info(
                f"DAO: Populating {len(original_field_values)} selective field values for new verification {new_verification_id}"
            )

            # Import your actual model
            # from models.eligibility_verification_values import EligibilityVerificationValues

            updated_count = 0

            for field_data in original_field_values:
                try:
                    # Find the corresponding field in the new verification using your actual model
                    existing_value = (
                        db.session.query(EligibilityVerificationValues)
                        .filter(
                            and_(
                                EligibilityVerificationValues.eligibility_verification_insplanid
                                == iv_insplan_id,
                                EligibilityVerificationValues.practicefieldid
                                == field_data["practicefieldid"],
                                EligibilityVerificationValues.tenantid == tenant_id,
                            )
                        )
                        .first()
                    )

                    if existing_value:
                        # Update the existing record with values from original
                        update_made = False

                        if (
                            field_data.get("fieldvalue")
                            and str(field_data["fieldvalue"]).strip()
                        ):
                            existing_value.fieldvalue = field_data["fieldvalue"]
                            update_made = True

                        if field_data.get("ismanuallyentered") is not None:
                            existing_value.ismanuallyentered = field_data[
                                "ismanuallyentered"
                            ]
                            update_made = True

                        if (
                            field_data.get("source")
                            and str(field_data["source"]).strip()
                        ):
                            existing_value.source = field_data["source"]
                            update_made = True

                        if update_made:
                            existing_value.lastmodifiedby = updated_by_user_id
                            existing_value.lastupdateddate = datetime.now(timezone.utc)
                            updated_count += 1

                            logger.debug(
                                f"DAO: Updated field {field_data['practicefieldid']} ({field_data.get('fieldname', 'Unknown')})"
                            )

                    else:
                        logger.warning(
                            f"DAO: Could not find matching field for practicefieldid {field_data['practicefieldid']}"
                        )

                except Exception as field_error:
                    logger.error(
                        f"DAO: Error updating field {field_data.get('practicefieldid', 'Unknown')}: {str(field_error)}"
                    )
                    # Continue with other fields even if one fails

            # Commit all changes
            db.session.commit()

            logger.info(
                f"DAO: Successfully populated {updated_count} selective field values"
            )
            return updated_count

        except Exception as e:
            logger.error(
                f"DAO: Error populating selective verification values: {str(e)}"
            )
            db.session.rollback()
            raise Exception(f"Database error populating selective values: {str(e)}")
