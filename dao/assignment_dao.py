# from models import db
# from models.employee import Employee
# from models.role import Role
# from models.user import User
# from models.user_assignment import UserAssignment
# from models.eligibility_verification import EligibilityVerification
# import logging
# from datetime import datetime, timezone

# logger = logging.getLogger(__name__)

# class AssignmentDAO:
    
#     def get_assignment_users_by_roles(self, tenant_id):
#         """
#         Get all active users for assignment roles grouped by role
#         """
#         try:
#             logger.info(f"DAO: Fetching assignment users for tenant {tenant_id}")

#             # Define the roles we want for assignments
#             assignment_roles = [
#                 'Day Shift Executive',
#                 'Night Shift Lead', 
#                 'Night Shift Executive',
#                 'Quality Control'
#             ]

#             # Query to get all active employees with their user info and roles
#             query = db.session.query(
#                 Employee.emp_id,
#                 Employee.user_id,
#                 User.first_name,
#                 User.last_name,
#                 Role.role_name
#             ).join(
#                 User, Employee.user_id == User.user_id
#             ).join(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 Employee.tenant_id == tenant_id,
#                 Employee.is_active == True,
#                 User.status == 'active',
#                 Role.isactive == True,
#                 Role.role_name.in_(assignment_roles)
#             ).order_by(
#                 Role.role_name, User.first_name, User.last_name
#             )

#             results = query.all()
#             logger.info(f"DAO: Found {len(results)} active assignment users")

#             return results

#         except Exception as e:
#             logger.error(f"DAO: Error fetching assignment users: {str(e)}")
#             raise Exception(f"Database error retrieving assignment users: {str(e)}")
    
#     def get_employee_by_user_id(self, user_id, tenant_id):
#         """
#         Get employee record by user_id
#         """
#         try:
#             logger.info(f"DAO: Getting employee for user_id {user_id}")
            
#             employee = Employee.query.filter_by(
#                 user_id=user_id,
#                 tenant_id=tenant_id,
#                 is_active=True
#             ).first()
            
#             return employee
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting employee by user_id: {str(e)}")
#             raise Exception(f"Database error retrieving employee: {str(e)}")
    
#     # def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#     #     """
#     #     Assign verification to an employee and create assignment history
#     #     """
#     #     try:
#     #         logger.info(f"DAO: Assigning verification {verification_id} to employee {assigned_to_emp_id}")
            
#     #         # Get current user's employee record
#     #         assigned_by_employee = self.get_employee_by_user_id(assigned_by_user_id, tenant_id)
#     #         if not assigned_by_employee:
#     #             raise Exception(f"Employee record not found for user {assigned_by_user_id}")
            
#     #         # Get verification
#     #         verification = EligibilityVerification.query.filter_by(
#     #             verificationid=verification_id,
#     #             tenantid=tenant_id
#     #         ).first()
            
#     #         if not verification:
#     #             raise Exception(f"Verification {verification_id} not found")
            
#     #         # Store previous owner
#     #         previous_owner_emp_id = verification.currentowner
            
#     #         # FIXED: Update verification with emp_id values
#     #         verification.currentowner = assigned_to_emp_id
#     #         verification.assignedto = assigned_to_emp_id  # FIXED: Store emp_id instead of user_id
#     #         verification.assignedby = assigned_by_employee.emp_id  # FIXED: Store emp_id instead of user_id
#     #         verification.assigneddate = datetime.now(timezone.utc)
#     #         verification.lastmodifiedby = assigned_by_user_id  # This one stays as user_id for maintenance
#     #         verification.lastupdateddate = datetime.now(timezone.utc)
            
#     #         # Create assignment history record
#     #         assignment_history = UserAssignment(
#     #             tenantid=tenant_id,
#     #             assignedto=assigned_to_emp_id,
#     #             assignedby=assigned_by_employee.emp_id,
#     #             verificationid=verification_id,
#     #             previousassignedto=previous_owner_emp_id,
#     #             assignmentdate=datetime.now(timezone.utc),
#     #             createddate=datetime.now(timezone.utc),
#     #             lastupdateddate=datetime.now(timezone.utc),
#     #             createdby=assigned_by_user_id,
#     #             lastmodifiedby=assigned_by_user_id
#     #         )
            
#     #         db.session.add(assignment_history)
#     #         db.session.commit()
            
#     #         logger.info(f"DAO: Assignment completed successfully")
#     #         return verification
            
#     #     except Exception as e:
#     #         logger.error(f"DAO: Error in assignment: {str(e)}")
#     #         db.session.rollback()
#     #         raise Exception(f"Database error during assignment: {str(e)}")
#     def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#         """
#         Assign verification to an employee and create assignment history
#         """
#         try:
#             logger.info(f"DAO: Assigning verification {verification_id} to employee {assigned_to_emp_id}")
            
#             # Get current user's employee record
#             assigned_by_employee = self.get_employee_by_user_id(assigned_by_user_id, tenant_id)
#             if not assigned_by_employee:
#                 raise Exception(f"Employee record not found for user {assigned_by_user_id}")
            
#             # Get verification
#             verification = EligibilityVerification.query.filter_by(
#                 verificationid=verification_id,
#                 tenantid=tenant_id
#             ).first()
            
#             if not verification:
#                 raise Exception(f"Verification {verification_id} not found")
            
#             # Store previous owner
#             previous_owner_emp_id = verification.currentowner
            
#             # Update verification with emp_id values and status
#             verification.currentowner = assigned_to_emp_id
#             verification.assignedto = assigned_to_emp_id
#             verification.assignedby = assigned_by_employee.emp_id
#             verification.assigneddate = datetime.now(timezone.utc)
#             verification.lastmodifiedby = assigned_by_user_id
#             verification.lastupdateddate = datetime.now(timezone.utc)
            
#             # NEW: Update status to "In Progress" when assigning
#             old_status = verification.verificationstatus
#             verification.verificationstatus = "In Progress"
#             verification.currentstatus = "In Progress"
            
#             logger.info(f"DAO: Status updated from '{old_status}' to 'In Progress' during assignment")
            
#             # Create assignment history record
#             assignment_history = UserAssignment(
#                 tenantid=tenant_id,
#                 assignedto=assigned_to_emp_id,
#                 assignedby=assigned_by_employee.emp_id,
#                 verificationid=verification_id,
#                 previousassignedto=previous_owner_emp_id,
#                 assignmentdate=datetime.now(timezone.utc),
#                 createddate=datetime.now(timezone.utc),
#                 lastupdateddate=datetime.now(timezone.utc),
#                 createdby=assigned_by_user_id,
#                 lastmodifiedby=assigned_by_user_id
#             )
            
#             db.session.add(assignment_history)
#             db.session.commit()
            
#             logger.info(f"DAO: Assignment completed successfully with status update")
#             return verification
            
#         except Exception as e:
#             logger.error(f"DAO: Error in assignment: {str(e)}")
#             db.session.rollback()
#             raise Exception(f"Database error during assignment: {str(e)}")
#     def get_employee_with_role_by_emp_id(self, emp_id, tenant_id):
#         """
#         Get employee with role information by emp_id
#         """
#         try:
#             result = db.session.query(
#                 Employee.emp_id,
#                 Employee.user_id,
#                 User.first_name,
#                 User.last_name,
#                 Role.role_name
#             ).join(
#                 User, Employee.user_id == User.user_id
#             ).join(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 Employee.emp_id == emp_id,
#                 Employee.tenant_id == tenant_id,
#                 Employee.is_active == True
#             ).first()
            
#             return result
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting employee with role: {str(e)}")
#             raise Exception(f"Database error retrieving employee with role: {str(e)}")
    
    
    
#     def get_current_owner_role(self, verification_id, tenant_id):
#         """
#         Get the role of the current owner of a verification
#         """
#         try:
#             logger.info(f"DAO: Getting current owner role for verification {verification_id}")
            
#             result = db.session.query(
#                 EligibilityVerification.currentowner,
#                 Role.role_name
#             ).outerjoin(
#                 Employee, EligibilityVerification.currentowner == Employee.emp_id
#             ).outerjoin(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 EligibilityVerification.verificationid == verification_id,
#                 EligibilityVerification.tenantid == tenant_id
#             ).first()
            
#             if result and result[0]:  # If there's a current owner
#                 return result[1]  # Return role_name
#             return None
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting current owner role: {str(e)}")
#             return None
# from models import db
# from models.employee import Employee
# from models.role import Role
# from models.user import User
# from models.user_assignment import UserAssignment
# from models.eligibility_verification import EligibilityVerification
# import logging
# from datetime import datetime, timezone
# from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
# logger = logging.getLogger(__name__)


# class AssignmentDAO:
    
#     def get_assignment_users_by_roles(self, tenant_id):
#         """
#         Get all active users for assignment roles grouped by role
#         """
#         try:
#             logger.info(f"DAO: Fetching assignment users for tenant {tenant_id}")

#             # Define the roles we want for assignments
#             assignment_roles = [
#                 'Day Shift Executive',
#                 'Night Shift Lead', 
#                 'Night Shift Executive',
#                 'Quality Control'
#             ]

#             # Query to get all active employees with their user info and roles
#             query = db.session.query(
#                 Employee.emp_id,
#                 Employee.user_id,
#                 User.first_name,
#                 User.last_name,
#                 Role.role_name
#             ).join(
#                 User, Employee.user_id == User.user_id
#             ).join(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 Employee.tenant_id == tenant_id,
#                 Employee.is_active == True,
#                 User.status == 'active',
#                 Role.isactive == True,
#                 Role.role_name.in_(assignment_roles)
#             ).order_by(
#                 Role.role_name, User.first_name, User.last_name
#             )

#             results = query.all()
#             logger.info(f"DAO: Found {len(results)} active assignment users")

#             return results

#         except Exception as e:
#             logger.error(f"DAO: Error fetching assignment users: {str(e)}")
#             raise Exception(f"Database error retrieving assignment users: {str(e)}")
    
#     def get_employee_by_user_id(self, user_id, tenant_id):
#         """
#         Get employee record by user_id
#         """
#         try:
#             logger.info(f"DAO: Getting employee for user_id {user_id}")
            
#             employee = Employee.query.filter_by(
#                 user_id=user_id,
#                 tenant_id=tenant_id,
#                 is_active=True
#             ).first()
            
#             return employee
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting employee by user_id: {str(e)}")
#             raise Exception(f"Database error retrieving employee: {str(e)}")

#     def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#         """
#         Assign verification to an employee and create assignment history
#         """
#         try:
#             logger.info(f"DAO: Assigning verification {verification_id} to employee {assigned_to_emp_id}")
            
#             # Get current user's employee record
#             assigned_by_employee = self.get_employee_by_user_id(assigned_by_user_id, tenant_id)
#             if not assigned_by_employee:
#                 raise Exception(f"Employee record not found for user {assigned_by_user_id}")
            
#             # Get verification
#             verification = EligibilityVerification.query.filter_by(
#                 verificationid=verification_id,
#                 tenantid=tenant_id
#             ).first()
            
#             if not verification:
#                 raise Exception(f"Verification {verification_id} not found")
            
#             # Store previous owner
#             previous_owner_emp_id = verification.currentowner
            
#             # Update verification with emp_id values and status
#             verification.currentowner = assigned_to_emp_id
#             verification.assignedto = assigned_to_emp_id
#             verification.assignedby = assigned_by_employee.emp_id
#             verification.assigneddate = datetime.now(timezone.utc)
#             verification.lastmodifiedby = assigned_by_user_id
#             verification.lastupdateddate = datetime.now(timezone.utc)
            
#             # NEW: Update status to "In Progress" when assigning
#             old_status = verification.verificationstatus
#             verification.verificationstatus = "In Progress"
#             verification.currentstatus = "In Progress"
            
#             logger.info(f"DAO: Status updated from '{old_status}' to 'In Progress' during assignment")
            
#             # Create assignment history record
#             assignment_history = UserAssignment(
#                 tenantid=tenant_id,
#                 assignedto=assigned_to_emp_id,
#                 assignedby=assigned_by_employee.emp_id,
#                 verificationid=verification_id,
#                 previousassignedto=previous_owner_emp_id,
#                 assignmentdate=datetime.now(timezone.utc),
#                 createddate=datetime.now(timezone.utc),
#                 lastupdateddate=datetime.now(timezone.utc),
#                 createdby=assigned_by_user_id,
#                 lastmodifiedby=assigned_by_user_id
#             )
            
#             db.session.add(assignment_history)
#             db.session.commit()
            
#             logger.info(f"DAO: Assignment completed successfully with status update")
#             return verification
            
#         except Exception as e:
#             logger.error(f"DAO: Error in assignment: {str(e)}")
#             db.session.rollback()
#             raise Exception(f"Database error during assignment: {str(e)}")
#     def get_employee_with_role_by_emp_id(self, emp_id, tenant_id):
#         """
#         Get employee with role information by emp_id
#         """
#         try:
#             result = db.session.query(
#                 Employee.emp_id,
#                 Employee.user_id,
#                 User.first_name,
#                 User.last_name,
#                 Role.role_name
#             ).join(
#                 User, Employee.user_id == User.user_id
#             ).join(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 Employee.emp_id == emp_id,
#                 Employee.tenant_id == tenant_id,
#                 Employee.is_active == True
#             ).first()
            
#             return result
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting employee with role: {str(e)}")
#             raise Exception(f"Database error retrieving employee with role: {str(e)}")
    
    
    
#     def get_current_owner_role(self, verification_id, tenant_id):
#         """
#         Get the role of the current owner of a verification
#         """
#         try:
#             logger.info(f"DAO: Getting current owner role for verification {verification_id}")
            
#             result = db.session.query(
#                 EligibilityVerification.currentowner,
#                 Role.role_name
#             ).outerjoin(
#                 Employee, EligibilityVerification.currentowner == Employee.emp_id
#             ).outerjoin(
#                 Role, Employee.role_id == Role.role_id
#             ).filter(
#                 EligibilityVerification.verificationid == verification_id,
#                 EligibilityVerification.tenantid == tenant_id
#             ).first()
            
#             if result and result[0]:  # If there's a current owner
#                 return result[1]  # Return role_name
#             return None
            
#         except Exception as e:
#             logger.error(f"DAO: Error getting current owner role: {str(e)}")
#             return None
from models import db
from models.employee import Employee
from models.role import Role
from models.user import User
from models.user_assignment import UserAssignment
from models.eligibility_verification import EligibilityVerification
import logging
from datetime import datetime, timezone
from sqlalchemy import text

logger = logging.getLogger(__name__)

class AssignmentDAO:
    
    def get_assignment_users_by_roles(self, tenant_id):
        """
        Get all active users for assignment roles grouped by role
        """
        try:
            logger.info(f"DAO: Fetching assignment users for tenant {tenant_id}")

            # Define the roles we want for assignments
            assignment_roles = [
                'Day Shift Executive',
                'Night Shift Lead', 
                'Night Shift Executive',
                'Quality Control'
            ]

            # Query to get all active employees with their user info and roles
            query = db.session.query(
                Employee.emp_id,
                Employee.user_id,
                User.first_name,
                User.last_name,
                Role.role_name
            ).join(
                User, Employee.user_id == User.user_id
            ).join(
                Role, Employee.role_id == Role.role_id
            ).filter(
                Employee.tenant_id == tenant_id,
                Employee.is_active == True,
                User.status == 'active',
                Role.isactive == True,
                Role.role_name.in_(assignment_roles)
            ).order_by(
                Role.role_name, User.first_name, User.last_name
            )

            results = query.all()
            logger.info(f"DAO: Found {len(results)} active assignment users")

            return results

        except Exception as e:
            logger.error(f"DAO: Error fetching assignment users: {str(e)}")
            raise Exception(f"Database error retrieving assignment users: {str(e)}")
    
    def get_employee_by_user_id(self, user_id, tenant_id):
        """
        Get employee record by user_id
        """
        try:
            logger.info(f"DAO: Getting employee for user_id {user_id}")
            
            employee = Employee.query.filter_by(
                user_id=user_id,
                tenant_id=tenant_id,
                is_active=True
            ).first()
            
            return employee
            
        except Exception as e:
            logger.error(f"DAO: Error getting employee by user_id: {str(e)}")
            raise Exception(f"Database error retrieving employee: {str(e)}")

    def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
        """
        Assign verification to an employee and create assignment history
        """
        try:
            logger.info(f"DAO: Assigning verification {verification_id} to employee {assigned_to_emp_id}")
            
            # Get current user's employee record
            assigned_by_employee = self.get_employee_by_user_id(assigned_by_user_id, tenant_id)
            if not assigned_by_employee:
                raise Exception(f"Employee record not found for user {assigned_by_user_id}")
            
            # Get verification
            verification = EligibilityVerification.query.filter_by(
                verificationid=verification_id,
                tenantid=tenant_id
            ).first()
            
            if not verification:
                raise Exception(f"Verification {verification_id} not found")
            
            # Store previous owner
            previous_owner_emp_id = verification.currentowner
            
            # Update verification with emp_id values and status
            verification.currentowner = assigned_to_emp_id
            verification.assignedto = assigned_to_emp_id
            verification.assignedby = assigned_by_employee.emp_id
            verification.assigneddate = datetime.now(timezone.utc)
            verification.lastmodifiedby = assigned_by_user_id
            verification.lastupdateddate = datetime.now(timezone.utc)
            
            # Update status to "In Progress" when assigning
            old_status = verification.verificationstatus
            verification.verificationstatus = "In Progress"
            verification.currentstatus = "In Progress"
            
            logger.info(f"DAO: Status updated from '{old_status}' to 'In Progress' during assignment")
            
            # Create assignment history record
            assignment_history = UserAssignment(
                tenantid=tenant_id,
                assignedto=assigned_to_emp_id,
                assignedby=assigned_by_employee.emp_id,
                verificationid=verification_id,
                previousassignedto=previous_owner_emp_id,
                assignmentdate=datetime.now(timezone.utc),
                createddate=datetime.now(timezone.utc),
                lastupdateddate=datetime.now(timezone.utc),
                createdby=assigned_by_user_id,
                lastmodifiedby=assigned_by_user_id
            )
            
            db.session.add(assignment_history)
            db.session.commit()
            
            logger.info(f"DAO: Assignment completed successfully with status update")
            return verification
            
        except Exception as e:
            logger.error(f"DAO: Error in assignment: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error during assignment: {str(e)}")

    def get_employee_with_role_by_emp_id(self, emp_id, tenant_id):
        """
        Get employee with role information by emp_id
        """
        try:
            result = db.session.query(
                Employee.emp_id,
                Employee.user_id,
                User.first_name,
                User.last_name,
                Role.role_name
            ).join(
                User, Employee.user_id == User.user_id
            ).join(
                Role, Employee.role_id == Role.role_id
            ).filter(
                Employee.emp_id == emp_id,
                Employee.tenant_id == tenant_id,
                Employee.is_active == True
            ).first()
            
            return result
            
        except Exception as e:
            logger.error(f"DAO: Error getting employee with role: {str(e)}")
            raise Exception(f"Database error retrieving employee with role: {str(e)}")

    def get_current_owner_role(self, verification_id, tenant_id):
        """
        Get the role of the current owner of a verification
        """
        try:
            logger.info(f"DAO: Getting current owner role for verification {verification_id}")
            
            result = db.session.query(
                EligibilityVerification.currentowner,
                Role.role_name
            ).outerjoin(
                Employee, EligibilityVerification.currentowner == Employee.emp_id
            ).outerjoin(
                Role, Employee.role_id == Role.role_id
            ).filter(
                EligibilityVerification.verificationid == verification_id,
                EligibilityVerification.tenantid == tenant_id
            ).first()
            
            if result and result[0]:  # If there's a current owner
                return result[1]  # Return role_name
            return None
            
        except Exception as e:
            logger.error(f"DAO: Error getting current owner role: {str(e)}")
            return None

    # NEW METHODS FOR PRACTICE ASSIGNMENTS

    def create_assignment_rule(self, tenant_id, rule_name, description, condition, assigned_to_emp_id, practice_id, created_by_user_id):
        """
        Create an assignment rule for Day Shift lead to practice
        """
        try:
            logger.info(f"DAO: Creating assignment rule for employee {assigned_to_emp_id} and practice {practice_id}")
            
            # Check for duplicates first
            if self.check_existing_assignment_rule(assigned_to_emp_id, practice_id, tenant_id):
                logger.warning(f"DAO: Assignment rule already exists for employee {assigned_to_emp_id} and practice {practice_id}")
                return None  # Return None to indicate skip
            
            # Fix sequence before creating
            self.fix_sequence_if_needed()
            
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
            assignment_rule = EligibilityVerificationAssignmentRules(
                tenantid=tenant_id,
                rulename=rule_name,
                description=description,
                condition=condition,
                assignedto=assigned_to_emp_id,
                practiceid=practice_id,
                issystemdefault=True,
                isactive=True,
                createddate=datetime.now(timezone.utc),
                lastupdateddate=datetime.now(timezone.utc),
                createdby=created_by_user_id,
                lastmodifiedby=created_by_user_id
            )
            
            db.session.add(assignment_rule)
            db.session.flush()  # Get the rule ID without committing
            
            logger.info(f"DAO: Assignment rule created with ID: {assignment_rule.ruleid}")
            return assignment_rule
            
        except Exception as e:
            logger.error(f"DAO: Error creating assignment rule: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error creating assignment rule: {str(e)}")

    # def check_existing_assignment_rule(self, emp_id, practice_id, tenant_id):
    #     """
    #     Check if assignment rule already exists for employee and practice
    #     """
    #     try:
    #         from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
    #         # Check for any existing rule (active or inactive)
    #         existing_rule = EligibilityVerificationAssignmentRules.query.filter_by(
    #             assignedto=emp_id,
    #             practiceid=practice_id,
    #             tenantid=tenant_id
    #         ).first()
            
    #         if existing_rule:
    #             if existing_rule.isactive:
    #                 logger.info(f"DAO: Active assignment rule already exists (ID: {existing_rule.ruleid})")
    #                 return True
    #             else:
    #                 # Reactivate the existing rule
    #                 logger.info(f"DAO: Reactivating existing inactive rule (ID: {existing_rule.ruleid})")
    #                 existing_rule.isactive = True
    #                 existing_rule.lastupdateddate = datetime.now(timezone.utc)
    #                 db.session.flush()
    #                 return True
            
    #         return False
            
    #     except Exception as e:
    #         logger.error(f"DAO: Error checking existing assignment rule: {str(e)}")
    #         return False
    def check_existing_assignment_rule(self, emp_id, practice_id, tenant_id):
        """
        Check if assignment rule already exists for employee and practice
        MODIFIED: Prevent same practice being assigned to multiple employees
        """
        try:
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
            # NEW: Check if practice is already assigned to ANY employee
            existing_practice_assignment = EligibilityVerificationAssignmentRules.query.filter_by(
                practiceid=practice_id,
                tenantid=tenant_id,
                isactive=True
            ).first()
            
            if existing_practice_assignment:
                if existing_practice_assignment.assignedto == emp_id:
                    logger.info(f"DAO: Practice {practice_id} already assigned to this employee {emp_id}")
                    return True
                else:
                    logger.warning(f"DAO: Practice {practice_id} already assigned to employee {existing_practice_assignment.assignedto}")
                    raise Exception(f"Practice is already assigned to another employee (ID: {existing_practice_assignment.assignedto})")
            
            return False
            
        except Exception as e:
            if "already assigned to another employee" in str(e):
                raise e  # Re-raise the validation error
            logger.error(f"DAO: Error checking existing assignment rule: {str(e)}")
            return False
    def fix_sequence_if_needed(self):
        """
        Fix sequence if it's out of sync
        """
        try:
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
            # Get maximum existing ruleid
            max_existing = db.session.query(
                db.func.max(EligibilityVerificationAssignmentRules.ruleid)
            ).scalar() or 0
            
            # Reset sequence to be safe
            new_seq_val = max_existing + 1
            db.session.execute(
                text(f"SELECT setval('eligibility_verification_assignmentrules_ruleid_seq', {new_seq_val})")
            )
            logger.info(f"DAO: Set sequence to {new_seq_val}")
            
        except Exception as e:
            logger.warning(f"DAO: Could not fix sequence: {str(e)}")

    def get_employee_assignment_rules(self, emp_id, tenant_id):
        """
        Get all active assignment rules for an employee
        """
        try:
            logger.info(f"DAO: Getting assignment rules for employee {emp_id}")
            
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            from models.practice import Practice
            
            query = db.session.query(
                EligibilityVerificationAssignmentRules.ruleid,
                EligibilityVerificationAssignmentRules.rulename,
                EligibilityVerificationAssignmentRules.description,
                EligibilityVerificationAssignmentRules.practiceid,
                Practice.practicename,
                EligibilityVerificationAssignmentRules.isactive
            ).join(
                Practice, EligibilityVerificationAssignmentRules.practiceid == Practice.practiceid
            ).filter(
                EligibilityVerificationAssignmentRules.assignedto == emp_id,
                EligibilityVerificationAssignmentRules.tenantid == tenant_id,
                EligibilityVerificationAssignmentRules.isactive == True
            ).order_by(Practice.practicename)
            
            results = query.all()
            logger.info(f"DAO: Found {len(results)} active assignment rules for employee {emp_id}")
            
            return results
            
        except Exception as e:
            logger.error(f"DAO: Error getting assignment rules: {str(e)}")
            raise Exception(f"Database error retrieving assignment rules: {str(e)}")

    def deactivate_assignment_rules_for_practices(self, emp_id, tenant_id, practice_ids, updated_by_user_id):
        """
        Deactivate assignment rules for specific practices
        """
        try:
            logger.info(f"DAO: Deactivating assignment rules for employee {emp_id} and practices {practice_ids}")
            
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
            rules = EligibilityVerificationAssignmentRules.query.filter(
                EligibilityVerificationAssignmentRules.assignedto == emp_id,
                EligibilityVerificationAssignmentRules.tenantid == tenant_id,
                EligibilityVerificationAssignmentRules.practiceid.in_(practice_ids),
                EligibilityVerificationAssignmentRules.isactive == True
            ).all()
            
            for rule in rules:
                rule.isactive = False
                rule.lastmodifiedby = updated_by_user_id
                rule.lastupdateddate = datetime.now(timezone.utc)
            
            logger.info(f"DAO: Prepared to deactivate {len(rules)} assignment rules")
            return len(rules)
            
        except Exception as e:
            logger.error(f"DAO: Error deactivating assignment rules: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error deactivating assignment rules: {str(e)}")

    def get_active_practices_for_tenant(self, tenant_id):
        """
        Get all active practices for a tenant
        """
        try:
            logger.info(f"DAO: Getting active practices for tenant {tenant_id}")
            
            from models.practice import Practice
            
            practices = Practice.query.filter_by(
                tenantid=tenant_id,
                status='Active'
            ).order_by(Practice.practicename).all()
            
            practice_list = []
            for practice in practices:
                practice_list.append({
                    'practice_id': practice.practiceid,
                    'practice_name': practice.practicename
                })
            
            logger.info(f"DAO: Found {len(practice_list)} active practices")
            return practice_list
            
        except Exception as e:
            logger.error(f"DAO: Error getting active practices: {str(e)}")
            raise Exception(f"Database error retrieving active practices: {str(e)}")

    def reset_assignment_rule_sequence(self):
        """
        Manually reset the sequence - utility method
        """
        try:
            from models.eligibility_verification_assignmentrules import EligibilityVerificationAssignmentRules
            
            # Get the maximum ruleid
            max_rule_id = db.session.query(
                db.func.max(EligibilityVerificationAssignmentRules.ruleid)
            ).scalar() or 0
            
            # Reset the sequence
            new_seq_val = max_rule_id + 1
            db.session.execute(
                text(f"ALTER SEQUENCE eligibility_verification_assignmentrules_ruleid_seq RESTART WITH {new_seq_val}")
            )
            db.session.commit()
            
            logger.info(f"DAO: Manually reset sequence to start from {new_seq_val}")
            return True
            
        except Exception as e:
            logger.error(f"DAO: Error manually resetting sequence: {str(e)}")
            db.session.rollback()
            return False