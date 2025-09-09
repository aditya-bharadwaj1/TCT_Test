import sys
import logging
from flask import Flask, request, jsonify
from flask_cors import CORS
from models import db
from models.user import User
from models.link import Link
from services.user_service import UserService
from utils.auth import token_required
from config.config_loader import load_config
from werkzeug.security import generate_password_hash
import jwt
from datetime import datetime, timedelta, timezone
import os
from services.practice_insurance_service import PracticeInsuranceService
from models.insurance_provider import InsuranceProvider


# Add these imports to your app.py
from services.employee_service import EmployeeService

# Import the new spreadsheet processing service
from services.spreadsheet_processing_service import SpreadsheetProcessingService
from models.practice import Practice
from models.fileupload import FileUpload
from models.eligibility_verification import EligibilityVerification
from services.eligibility_verification_service import EligibilityVerificationService
from services.practice_service import PracticeService
from services.role_service import RoleService
from models.role import Role
from services.insurance_provider_service import InsuranceProviderService
from services.tenant_service import TenantService
from services.assignment_service import AssignmentService
from services.pdf_scheduler_service import PDFSchedulerService
from services.pdf_generation_service import PdfGenerationService
from services.patient_service import PatientService
from services.activity_log_service import ActivityLogService

# ====================================================================
# LOGGING CONFIGURATION - ADD THIS SECTION
# ====================================================================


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
            logging.FileHandler(os.path.join(logs_dir, "app.log"), encoding="utf-8"),
        ],
    )
    # Set console encoding explicitly
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream == sys.stdout:
            handler.stream.reconfigure(encoding="utf-8")

    # Set specific logger levels if needed
    # For example, to reduce noise from other libraries:
    logging.getLogger("werkzeug").setLevel(
        logging.WARNING
    )  # Reduce Flask's built-in server logs
    logging.getLogger("urllib3").setLevel(logging.WARNING)  # Reduce HTTP library logs

    logging.info("Logging configuration initialized")


# Initialize logging BEFORE creating the logger
setup_logging()

# Now create the logger
logger = logging.getLogger(__name__)

# ====================================================================
# FLASK APP CONFIGURATION
# ====================================================================

# Load config
config = load_config()
app = Flask(__name__)
app.config["SECRET_KEY"] = config["FLASK"]["SECRET_KEY"]
app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"postgresql://{config['DATABASE']['USERNAME']}:{config['DATABASE']['PASSWORD']}@{config['DATABASE']['HOST']}:{config['DATABASE']['PORT']}/{config['DATABASE']['NAME']}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = config["DATABASE"]["TRACK_MODIFICATIONS"]
CORS(app)
db.init_app(app)

user_service = UserService()
employee_service = EmployeeService()
practice_service = PracticeService()
role_service = RoleService()
tenant_service = TenantService()
insurance_provider_service = InsuranceProviderService()
eligibility_verification_service = EligibilityVerificationService()
assignment_service = AssignmentService()
pdf_scheduler_service = PDFSchedulerService(app=app)
pdf_generation_service = PdfGenerationService()
patient_service = PatientService()
# Add this initialization with your other services (around line 80)
activity_log_service = ActivityLogService()
practice_insurance_service = PracticeInsuranceService()

# Log app startup
logger.info("Flask application starting up...")
logger.info(
    f"Database URI configured: postgresql://{config['DATABASE']['USERNAME']}:***@{config['DATABASE']['HOST']}:{config['DATABASE']['PORT']}/{config['DATABASE']['NAME']}"
)


pdf_scheduler_started = False


def initialize_pdf_scheduler(app):
    """Initialize PDF scheduler - similar to your notification scheduler pattern"""
    global pdf_scheduler_started

    if not os.environ.get("WERKZEUG_RUN_MAIN") and app.debug:
        app.logger.info("### PARENT PROCESS: Skipping PDF scheduler initialization")
        return

    if not pdf_scheduler_started:
        app.logger.info(
            f"### MAIN PROCESS: Initializing PDF scheduler at {datetime.now()}"
        )

        try:
            app.logger.info(
                "=== Auto-starting PDF Processing Scheduler with Service Architecture ==="
            )

            # The start() method now handles API testing internally with new architecture
            result = pdf_scheduler_service.start_unified_scheduler()

            if result["success"]:
                pdf_scheduler_started = True
                app.logger.info(
                    "### MAIN PROCESS: PDF Processing Scheduler started successfully"
                )
                app.logger.info(f"   Status: {result['status']}")
                app.logger.info(
                    f"   Input Types: {result.get('enabled_input_types', [])}"
                )
                app.logger.info(f"   Providers: {result.get('enabled_providers', [])}")
                app.logger.info(
                    f"   Total Combinations: {result.get('config', {}).get('total_combinations', 0)}"
                )
            else:
                app.logger.error(
                    f"### MAIN PROCESS: Failed to auto-start PDF scheduler: {result['message']}"
                )
                app.logger.error(f"   Status: {result['status']}")

        except Exception as e:
            app.logger.error(
                f"### MAIN PROCESS: Error auto-starting PDF scheduler: {str(e)}"
            )
    else:
        app.logger.error("### MAIN PROCESS: PDF scheduler already running")


@app.route("/api/")
def home():
    logger.info("Home endpoint accessed")
    return {"status": "API Running"}


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json()
    logger.info(f"Register attempt for: {data['email']}")
    if User.query.filter_by(email=data["email"]).first():
        logger.warning("User already exists")
        return jsonify({"message": "User already exists"}), 409
    hashed_password = generate_password_hash(data["password"])
    role = Role.query.filter_by(role_name=data.get("user_role", "patient")).first()
    new_user = User(
        username=data["username"],
        email=data["email"],
        password_hash=hashed_password,
        role_id=role.role_id,
        status="active",
    )
    db.session.add(new_user)
    db.session.commit()
    logger.info("User registered successfully")
    return jsonify({"message": "User registered successfully"}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    logger.info(f"Login attempt for: {data['email']}")
    user = user_service.login(data["email"], data["password"])
    if user is None:
        logger.warning("Invalid login credentials")
        # Add after invalid credentials (before return jsonify):
        try:
            failed_user = User.query.filter_by(email=data["email"]).first()
            if failed_user:
                activity_log_service.log_user_login(
                    user_id=failed_user.user_id,
                    activity_type_id=5,  # AUTH005 - Login failed - invalid credentials
                    username=failed_user.username,
                    status="FAILED",
                    comments=f"Invalid credentials for email: {data['email']}",
                )
        except Exception as e:
            logger.error(f"Failed to log failed login: {str(e)}")
        return jsonify({"message": "Invalid credentials"}), 401
    if user == "inactive":
        logger.warning("Inactive user login attempt")
        # Add after inactive user (before return jsonify):
        try:
            inactive_user = User.query.filter_by(email=data["email"]).first()
            if inactive_user:
                activity_log_service.log_user_login(
                    user_id=inactive_user.user_id,
                    activity_type_id=6,  # AUTH006 - Login failed - inactive account
                    username=inactive_user.username,
                    status="FAILED",
                    comments=f"Login attempt on inactive account: {data['email']}",
                )
        except Exception as e:
            logger.error(f"Failed to log inactive login: {str(e)}")
        return jsonify({"message": "User is inactive"}), 403

    token = jwt.encode(
        {
            "user_id": user.user_id,
            "role_name": user.role.role_name,
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
        },
        app.config["SECRET_KEY"],
        algorithm="HS256",
    )

    redirect = config["FLASK"]["FRONTEND_LOGIN_URL"]
    logger.info("Login successful")
    try:
        activity_log_service.log_user_login(
            user_id=user.user_id,
            activity_type_id=1,  # AUTH001 - User login
            username=user.username,
            status="SUCCESS",
            comments=f"Successful login for user: {user.username} and role: {user.role.role_name}",
        )
    except Exception as e:
        logger.error(f"Failed to log successful login: {str(e)}")
    return jsonify(
        {
            "message": "Login successful",
            "token": token,
            "redirect_url": redirect,
            "username": user.username,
            "role_name": user.role.role_name,
        }
    ), 200


@app.route("/api/dashboard", methods=["GET"])
@token_required
def dashboard(current_user):
    logger.info(
        f"Dashboard accessed by user: {current_user.username} (Role: {current_user.user_role})"
    )
    return jsonify(
        {
            "message": f"Welcome {current_user.username}, this is your {current_user.user_role} dashboard."
        }
    )


@app.route("/api/roles", methods=["GET"])
@token_required
def get_all_roles(current_user):
    roles = Role.query.all()
    return jsonify([{"role_id": r.role_id, "role_name": r.role_name} for r in roles])


@app.route("/api/employees", methods=["POST"])
@token_required
def create_employee(current_user):
    """Create new employee with practice assignment support - Admin only"""
    logger.info(f"User {current_user.username} attempting to create a new employee.")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        data = request.get_json()
        logger.info(f"Received data for new employee creation: {data}")

        required_fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "emp_role",
            "password",
        ]
        for field in required_fields:
            if not data.get(field):
                logger.warning(f"Missing required field: {field}")
                return jsonify({"message": f"Field {field} is required"}), 400

        # Extract practice assignments for Day Shift lead
        practice_ids = data.get("practice_ids", [])
        if data["emp_role"] == "Day Shift lead" and practice_ids:
            logger.info(
                f"Day Shift lead creation with practice assignments: {practice_ids}"
            )

        result = employee_service.create_employee(
            {
                "username": data["username"],
                "email": data["email"],
                "first_name": data["first_name"],
                "last_name": data["last_name"],
                "emp_role": data["emp_role"],
                "password": data["password"],
                "country_code": data.get("country_code", "+1"),
                "phone_num": data.get("phone_num"),
                "practice_ids": practice_ids,  # Include practice assignments
            },
            current_user,
        )

        logger.info(
            f"Employee created successfully with emp_id={result['employee'].emp_id}"
        )

        # Log practice assignment results
        practice_assignments = result.get("practice_assignments", {})
        if practice_assignments.get("rules_created", 0) > 0:
            logger.info(
                f"Practice assignments: {practice_assignments['rules_created']} rules created"
            )
        elif practice_assignments.get("error"):
            logger.warning(
                f"Practice assignment error: {practice_assignments['error']}"
            )

        # Log activity
        try:
            activity_log_service.log_employee_creation(
                created_by_user_id=current_user.user_id,
                created_by_username=current_user.username,
                employee_data=data,
                employee_id=result["employee"].emp_id,
                user_id=result["user"].user_id,
            )
        except Exception as e:
            logger.error(f"Failed to log employee creation: {str(e)}")

        return jsonify(
            {
                "message": result["message"],
                "employee_id": result["employee"].emp_id,
                "user_id": result["user"].user_id,
                "declaration_link": result["declaration_link"],
                "practice_assignments": {
                    "rules_created": practice_assignments.get("rules_created", 0),
                    "assignments": practice_assignments.get("rules", []),
                    "success": practice_assignments.get("success", True),
                    "error": practice_assignments.get("error"),
                },
            }
        ), 201

    except ValueError as e:
        logger.error(f"Validation error while creating employee: {str(e)}")
        return jsonify({"message": str(e)}), 400
    except Exception as e:
        logger.exception("Failed to create employee")
        return jsonify({"message": f"Failed to create employee: {str(e)}"}), 500


@app.route("/api/employees/<int:emp_id>", methods=["PUT"])
@token_required
def update_employee(current_user, emp_id):
    """Update employee with practice assignment support - Admin only"""
    logger.info(f"User {current_user.username} attempting to update employee {emp_id}")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        data = request.get_json()
        logger.info(f"Update data received for employee {emp_id}: {data}")

        # Extract practice assignments for Day Shift lead
        practice_ids = data.get("practice_ids", [])
        if data.get("emp_role") == "Day Shift lead":
            logger.info(
                f"Day Shift lead update with practice assignments: {practice_ids}"
            )

        # Get employee and changes with practice assignments
        employee, changes_tracked, assignment_result = employee_service.update_employee(
            emp_id, data, current_user
        )

        if not employee:
            logger.warning(f"Employee with id {emp_id} not found for update")
            return jsonify({"message": "Employee not found"}), 404

        # Log activity only if there were actual changes
        if changes_tracked:
            try:
                activity_log_service.log_employee_update(
                    updated_by_user_id=current_user.user_id,
                    updated_by_username=current_user.username,
                    employee_id=emp_id,
                    changes_tracked=changes_tracked,
                )
                logger.info(
                    f"Activity logged for employee {emp_id} update with {len(changes_tracked)} changes"
                )
            except Exception as e:
                logger.error(f"Failed to log employee update: {str(e)}")
        else:
            logger.info(f"No changes made to employee {emp_id}, skipping activity log")

        logger.info(f"Employee {emp_id} updated successfully")
        logger.info(
            f"Practice assignments: {assignment_result['rules_added']} added, {assignment_result['rules_deactivated']} deactivated"
        )

        return jsonify(
            {
                "message": "Employee updated successfully",
                "employee_id": employee.emp_id,
                "changes_made": len(changes_tracked) if changes_tracked else 0,
                "practice_assignments": {
                    "rules_added": assignment_result["rules_added"],
                    "rules_deactivated": assignment_result["rules_deactivated"],
                    "added_rules": assignment_result.get("added_rules", []),
                },
            }
        ), 200

    except ValueError as e:
        logger.error(f"Validation error while updating employee: {str(e)}")
        return jsonify({"message": str(e)}), 400
    except Exception as e:
        logger.exception(f"Failed to update employee {emp_id}")
        return jsonify({"message": f"Failed to update employee: {str(e)}"}), 500


@app.route("/api/employees", methods=["GET"])
@token_required
def get_employees(current_user):
    """Get all employees - Admin only"""
    logger.info(f"User {current_user.username} attempting to retrieve all employees.")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        employees = employee_service.get_all_employees(current_user.tenant_id)
        logger.info(
            f"Retrieved {len(employees)} employees for tenant {current_user.tenant_id}"
        )

        employees_data = []
        for emp in employees:
            employees_data.append(
                {
                    "emp_id": emp.emp_id,
                    "user_id": emp.user_id,
                    "username": emp.username,
                    "role_id": emp.role_id,
                    "role_name": emp.role.role_name if emp.role else "N/A",
                    "country_code": emp.country_code,
                    "phone_num": emp.phone_num,
                    "is_active": emp.is_active,
                    "date_created": emp.date_created.isoformat()
                    if emp.date_created
                    else None,
                    "date_updated": emp.date_updated.isoformat()
                    if emp.date_updated
                    else None,
                    "user_info": {
                        "email": emp.user.email,
                        "first_name": emp.user.first_name,
                        "last_name": emp.user.last_name,
                        "status": emp.user.status,
                        "is_declared": emp.user.is_declared,
                    },
                }
            )

        return jsonify({"employees": employees_data, "count": len(employees_data)}), 200

    except Exception as e:
        logger.exception("Failed to retrieve employees")
        return jsonify({"message": f"Failed to retrieve employees: {str(e)}"}), 500


@app.route("/api/employees/<int:emp_id>", methods=["GET"])
@token_required
def get_employee(current_user, emp_id):
    """Get specific employee - Admin only"""
    logger.info(
        f"User {current_user.username} requesting details for employee {emp_id}"
    )

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        employee = employee_service.get_employee(emp_id)

        if not employee:
            logger.warning(f"Employee with id {emp_id} not found")
            return jsonify({"message": "Employee not found"}), 404

        role_name = (
            db.session.query(Role.role_name)
            .filter_by(role_id=employee.role_id)
            .scalar()
        )
        logger.info(f"Role name:{role_name}")
        logger.info(f"Employee {emp_id} data retrieved successfully.")
        employee_data = {
            "emp_id": employee.emp_id,
            "user_id": employee.user_id,
            "username": employee.username,
            "role_id": employee.role_id,
            "country_code": employee.country_code,
            "phone_num": employee.phone_num,
            "is_active": employee.is_active,
            "emp_role": role_name,
            "date_created": employee.date_created.isoformat()
            if employee.date_created
            else None,
            "date_updated": employee.date_updated.isoformat()
            if employee.date_updated
            else None,
            "user_info": {
                "email": employee.user.email,
                "first_name": employee.user.first_name,
                "last_name": employee.user.last_name,
                "status": employee.user.status,
                "is_declared": employee.user.is_declared,
                "last_login": employee.user.last_login.isoformat()
                if employee.user.last_login
                else None,
            },
        }

        return jsonify(employee_data), 200

    except Exception as e:
        logger.exception(f"Failed to retrieve employee {emp_id}")
        return jsonify({"message": f"Failed to retrieve employee: {str(e)}"}), 500


@app.route("/api/employees/<int:emp_id>", methods=["DELETE"])
@token_required
def delete_employee(current_user, emp_id):
    """Delete (deactivate) employee - Admin only"""
    logger.info(f"User {current_user.username} attempting to delete employee {emp_id}")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        employee = employee_service.delete_employee(emp_id, current_user)
        # 4. EMPLOYEE DELETION - Add in /employees/<int:emp_id> DELETE route
        # Add after successful employee deletion (after employee = employee_service.delete_employee):
        try:
            activity_log_service.log_employee_deletion(
                deleted_by_user_id=current_user.user_id,
                deleted_by_username=current_user.username,
                employee_id=emp_id,
            )
        except Exception as e:
            logger.error(f"Failed to log employee deletion: {str(e)}")
        if not employee:
            logger.warning(f"Employee with id {emp_id} not found for deletion")
            return jsonify({"message": "Employee not found"}), 404

        logger.info(f"Employee {emp_id} deactivated successfully")
        return jsonify(
            {
                "message": "Employee deactivated successfully",
                "employee_id": employee.emp_id,
            }
        ), 200

    except Exception as e:
        logger.exception(f"Failed to delete employee {emp_id}")
        return jsonify({"message": f"Failed to delete employee: {str(e)}"}), 500


@app.route("/api/employees/roles/<role>", methods=["GET"])
@token_required
def get_employees_by_role(current_user, role):
    """Get employees by role - Admin only"""
    logger.info(f"User {current_user.username} fetching employees with role '{role}'")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        employees = employee_service.get_employees_by_role(role, current_user.tenant_id)
        logger.info(f"Found {len(employees)} employees with role '{role}'")

        employees_data = []
        for emp in employees:
            employees_data.append(
                {
                    "emp_id": emp.emp_id,
                    "username": emp.username,
                    "role_id": emp.role_id,
                    "is_active": emp.is_active,
                    "user_info": {
                        "email": emp.user.email,
                        "first_name": emp.user.first_name,
                        "last_name": emp.user.last_name,
                    },
                }
            )

        return jsonify(
            {"employees": employees_data, "role": role, "count": len(employees_data)}
        ), 200

    except ValueError as e:
        logger.error(f"Validation error while fetching employees by role: {str(e)}")
        return jsonify({"message": str(e)}), 400
    except Exception as e:
        logger.exception(f"Failed to retrieve employees by role {role}")
        return jsonify({"message": f"Failed to retrieve employees: {str(e)}"}), 500


@app.route("/api/employee-declaration/<declaration_token>", methods=["POST"])
def process_employee_declaration(declaration_token):
    """Process employee declaration with password setup - Public endpoint"""
    try:
        logger.info(
            f"=== Declaration processing(POST) started for token: {declaration_token[:8]}... ==="
        )

        data = request.get_json()

        # Basic request validation
        if not data:
            logger.warning(
                f"Declaration failed: No data provided for token: {declaration_token[:8]}..."
            )
            # Log failed validation
            try:
                activity_log_service.log_declaration_validation_failed(
                    declaration_token=declaration_token,
                    error_reason="No data provided in request",
                )
            except Exception as e:
                logger.error(f"Failed to log declaration validation failure: {str(e)}")
            return jsonify({"message": "No data provided"}), 400

        # Delegate to service layer
        result = employee_service.process_employee_declaration(declaration_token, data)

        # Log successful declaration validation and password setup
        try:
            if result.get("user_id") and result.get("username"):
                # Log successful token validation (AUTH007)
                activity_log_service.log_declaration_validation_success(
                    user_id=result["user_id"],
                    username=result["username"],
                    email=result.get("email", ""),
                    declaration_token=declaration_token,
                )

                # Log successful password setup (AUTH009)
                activity_log_service.log_password_setup_completed(
                    user_id=result["user_id"],
                    username=result["username"],
                    email=result.get("email", ""),
                )

                logger.info(
                    f"Successfully logged declaration activities for user: {result['username']}"
                )
            else:
                logger.warning(
                    f"Declaration succeeded but missing user_id/username in result: {result}"
                )
        except Exception as e:
            logger.error(f"Failed to log declaration success activities: {str(e)}")

        logger.info(
            f"Declaration processed successfully for token: {declaration_token[:8]}..."
        )
        return jsonify(result), 200

    except ValueError as e:
        # Business logic errors (400 Bad Request) - Log as failed validation
        logger.warning(
            f"Declaration validation error for token {declaration_token[:8]}...: {str(e)}"
        )

        try:
            activity_log_service.log_declaration_validation_failed(
                declaration_token=declaration_token, error_reason=str(e)
            )
        except Exception as log_error:
            logger.error(
                f"Failed to log declaration validation failure: {str(log_error)}"
            )

        return jsonify({"message": str(e)}), 400

    except Exception as e:
        # Unexpected errors (500 Internal Server Error) - Log as failed validation
        logger.error(
            f"Unexpected error during declaration process for token {declaration_token[:8]}...: {e}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")

        try:
            activity_log_service.log_declaration_validation_failed(
                declaration_token=declaration_token,
                error_reason=f"Internal server error: {str(e)}",
            )
        except Exception as log_error:
            logger.error(
                f"Failed to log declaration validation failure: {str(log_error)}"
            )

        return jsonify({"message": "Internal server error"}), 500


# =============================================================================
# 3. ENHANCED GET DECLARATION INFO WITH VALIDATION LOGGING
# =============================================================================

# Also enhance the GET route to log validation attempts:


@app.route("/api/employee-declaration/<declaration_token>", methods=["GET"])
def get_declaration_info(declaration_token):
    """Get declaration info for frontend - Public endpoint"""
    try:
        logger.info(
            f"=== Retrieving declaration info started for token: {declaration_token[:8]}... ==="
        )

        # Verify token exists and is valid
        user = User.query.filter_by(declaration_token=declaration_token).first()
        link = Link.query.filter_by(code=declaration_token, status="OPEN").first()

        if not user or not link:
            logger.warning(
                f"Invalid or expired token during GET declaration: {declaration_token[:8]}..."
            )

            # Log failed validation attempt
            try:
                activity_log_service.log_declaration_validation_failed(
                    declaration_token=declaration_token,
                    error_reason="Invalid or expired declaration token",
                )
            except Exception as e:
                logger.error(
                    f"Failed to log GET declaration validation failure: {str(e)}"
                )

            return jsonify({"message": "Invalid or expired declaration token"}), 400

        # Check if link is expired
        if link.valid_until < datetime.now(timezone.utc):
            logger.warning(
                f"Declaration link expired for token: {declaration_token[:8]} (expired at {link.valid_until})"
            )

            # Log failed validation attempt
            try:
                activity_log_service.log_declaration_validation_failed(
                    declaration_token=declaration_token,
                    error_reason=f"Declaration link expired at {link.valid_until}",
                )
            except Exception as e:
                logger.error(f"Failed to log GET declaration expiry failure: {str(e)}")

            return jsonify({"message": "Declaration link has expired"}), 400

        logger.info(
            f"Token is valid. Fetching employee info for user ID: {user.user_id}"
        )

        # Get employee info
        employee = employee_service.dao.get_employee_by_user_id(user.user_id)
        logger.info(f"Employee info fetched successfully for user ID: {user.user_id}")

        response = {
            "valid": True,
            "employee_info": {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "role_id": employee.role_id if employee else None,
            },
            "expires_at": link.valid_until.isoformat(),
        }

        logger.info(
            f"Successfully returning declaration info for user: {user.username} (ID: {user.user_id})"
        )
        return jsonify(response), 200

    except Exception as e:
        logger.error(
            f"Error retrieving declaration info for token {declaration_token[:8]}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")

        # Log failed validation attempt
        try:
            activity_log_service.log_declaration_validation_failed(
                declaration_token=declaration_token,
                error_reason=f"Error retrieving declaration info: {str(e)}",
            )
        except Exception as log_error:
            logger.error(f"Failed to log GET declaration error: {str(log_error)}")

        return jsonify(
            {"message": f"Failed to retrieve declaration info: {str(e)}"}
        ), 500


@app.route("/api/practices", methods=["GET"])
@token_required
def get_practices(current_user):
    """
    Get all active practices for the current user's tenant.
    Only accessible by admin and Day Shift Executive roles.
    """
    try:
        user = User.query.filter_by(user_id=current_user.user_id).first()
        logger.info(
            f"=== Fetching practices for user: {current_user.username}  (user id: {current_user.user_id} (Role: {user.role.role_name}) ==="
        )

        # Authorization check
        allowed_roles = ["admin", "Day Shift lead"]
        if current_user.user_role not in allowed_roles:
            logger.warning(
                f"Access denied for user {current_user.username}: role '{current_user.user_role}' not in {allowed_roles}"
            )
            return jsonify({"error": "Access denied"}), 403

        logger.info(f"User role authorization passed for: {current_user.user_role}")

        # ORM query
        practices = (
            Practice.query.filter_by(tenantid=current_user.tenant_id, status="Active")
            .order_by(Practice.practicename.asc())
            .all()
        )

        # Convert to dict
        practices_list = [
            {
                "id": p.practiceid,
                "name": p.practicename,
                "status": p.status,
                "address": p.address,
                "city": p.city,
                "state": p.state,
                "contactPerson": p.contactperson,
                "contactPhone": p.contactphone,
                "contactEmail": p.contactemail,
                "website": p.website,
            }
            for p in practices
        ]

        logger.info(
            f"Successfully retrieved {len(practices_list)} active practices for tenant: {current_user.tenant_id}"
        )

        return jsonify(
            {"success": True, "practices": practices_list, "count": len(practices_list)}
        ), 200

    except Exception as e:
        logger.error(f"Error fetching practices: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify({"success": False, "error": "Failed to fetch practices"}), 500


@app.route("/api/practice", methods=["POST"])
@token_required
def create_practice(current_user):
    data = request.get_json()
    data["tenantid"] = current_user.tenant_id
    data["createdby"] = current_user.user_id
    data["lastmodifiedby"] = current_user.user_id
    logger.info(f"Creating practice for tenant: {current_user.tenant_id}")
    new_practice = practice_service.create(data)
    # 13. PRACTICE CREATION - Add in create_practice route
    # Add after successful practice creation:
    try:
        activity_log_service.log_user_activity(
            user_id=current_user.user_id,
            user_name=current_user.username,
            action=f"Practice created: {data.get('practicename', 'N/A')}",
            status="SUCCESS",
            activity_type_id=16,  # PRAC001 - Practice created
            comments=f"Practice ID: {new_practice.practiceid}",
        )
    except Exception as e:
        logger.error(f"Failed to log practice creation: {str(e)}")
    return jsonify({"message": "Practice created", "id": new_practice.practiceid})


@app.route("/api/practice/<int:practice_id>", methods=["GET"])
@token_required
def get_practice(practice_id):
    logger.info(f"Fetching practice with ID: {practice_id}")
    practice = practice_service.get(practice_id)
    if not practice:
        logger.warning(f"Practice ID {practice_id} not found")
        return jsonify({"error": "Not found"}), 404
    practice_dict = {
        key: value
        for key, value in practice.__dict__.items()
        if key != "_sa_instance_state"
    }
    return jsonify(practice_dict)


@app.route("/api/practice", methods=["GET"])
@token_required
def list_practices(current_user):
    logger.info(f"Listing practices for tenant: {current_user.tenant_id}")

    try:
        # Use the updated service method that includes insurance associations
        practices = practice_service.list_all_by_tenant(current_user.tenant_id)
        return jsonify(practices), 200
    except Exception as e:
        logger.error(f"Error listing practices: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/practice-insurance-associations", methods=["POST"])
@token_required
def create_practice_insurance_association(current_user):
    """Create a new practice-insurance association"""
    try:
        data = request.get_json()
        practice_id = data.get("practice_id")
        insurance_id = data.get("insurance_id")

        if not practice_id or not insurance_id:
            return jsonify({"error": "Practice ID and Insurance ID are required"}), 400

        # Get practice and insurance names for logging
        practice = practice_service.get(practice_id)
        insurance = InsuranceProvider.query.get(insurance_id)

        if not practice or not insurance:
            return jsonify({"error": "Practice or Insurance not found"}), 404

        # Prepare association data
        association_data = {
            "practice_id": practice_id,
            "insurance_id": insurance_id,
            "tenant_id": current_user.tenant_id,
            "created_by": current_user.user_id,
        }

        association, was_modified = practice_insurance_service.create_association(
            association_data
        )

        if was_modified:
            # Log activity for creation or reactivation
            try:
                action_description = f"Practice-Insurance association: {practice.practicename} ↔ {insurance.providername}"
                # activity_code = (
                #     "PRAC_INS001"
                #     if association.createddate == association.lastupdateddate
                #     else "PRAC_INS003"
                # )
                action_type = (
                    "created"
                    if association.createddate == association.lastupdateddate
                    else "reactivated"
                )

                activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"{action_description} {action_type}",
                    status="SUCCESS",
                    activity_type_id=None,  # You'll need to add this to your activity_log_master
                    comments=f"Network Status: {association.networkstatus}",
                )
            except Exception as e:
                logger.error(
                    f"Failed to log practice-insurance association activity: {str(e)}"
                )

        logger.info(
            f"User {current_user.username} created/reactivated practice-insurance association: Practice {practice_id} - Insurance {insurance_id}"
        )

        return jsonify(
            {
                "message": "Association processed successfully",
                "action": "reactivated" if not was_modified else "created",
                "network_status": association.networkstatus,
            }
        ), 201 if was_modified else 200

    except Exception as e:
        logger.error(f"Error creating practice-insurance association: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


@app.route(
    "/api/practice-insurance-associations/<int:association_id>", methods=["DELETE"]
)
@token_required
def remove_practice_insurance_association(current_user, association_id):
    """Remove a practice-insurance association"""
    try:
        # Check if association exists and belongs to current tenant
        association = practice_insurance_service.get_association_by_id(association_id)
        if not association:
            return jsonify({"error": "Association not found"}), 404

        if association.tenantid != current_user.tenant_id:
            return jsonify({"error": "Access denied"}), 403

        # Get practice and insurance names for logging before removal
        practice = practice_service.get(association.practiceid)
        insurance = InsuranceProvider.query.get(association.insuranceproviderid)

        removed_association = practice_insurance_service.remove_association(
            association_id, current_user.user_id
        )
        if not removed_association:
            return jsonify({"error": "Association not found"}), 404

        # Log activity for removal
        try:
            action_description = f"Practice-Insurance association: {practice.practicename} ↔ {insurance.providername}"
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"{action_description} removed (set to Out-Network)",
                status="SUCCESS",
                activity_type_id=None,  # You'll need to add this to your activity_log_master
                comments="Network Status: Out-Network",
            )
        except Exception as e:
            logger.error(
                f"Failed to log practice-insurance association removal: {str(e)}"
            )

        logger.info(
            f"User {current_user.username} removed practice-insurance association ID: {association_id}"
        )

        return jsonify(
            {
                "message": "Association removed successfully",
                "network_status": "Out-Network",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error removing practice-insurance association : {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/practice/<int:practice_id>/insurance-associations", methods=["GET"])
@token_required
def get_practice_insurance_associations(current_user, practice_id):
    """Get all insurance associations for a specific practice"""
    try:
        associations = practice_insurance_service.get_associations_by_practice(
            practice_id
        )

        return jsonify(
            {"success": True, "practice_id": practice_id, "associations": associations}
        ), 200

    except Exception as e:
        logger.error(
            f"Error fetching associations for practice {practice_id}: {str(e)}"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/insurances", methods=["GET"])
@token_required
def get_active_insurances(current_user):
    """Get all active insurance providers for dropdown selection"""
    try:
        insurance_providers = (
            InsuranceProvider.query.filter_by(
                tenantid=current_user.tenant_id, isactive=True
            )
            .order_by(InsuranceProvider.providername.asc())
            .all()
        )

        insurances_list = [
            {
                "id": provider.insuranceproviderid,
                "name": provider.providername,
                "status": "Active" if provider.isactive else "Inactive",
            }
            for provider in insurance_providers
        ]

        return jsonify(
            {
                "success": True,
                "insurances": insurances_list,
                "count": len(insurances_list),
            }
        ), 200

    except Exception as e:
        logger.error(f"Error fetching active insurance providers: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/practice/<int:practice_id>", methods=["PUT"])
@token_required
def update_practice(current_user, practice_id):
    """Update practice with change tracking"""
    logger.info(
        f"User {current_user.username} attempting to update practice {practice_id}"
    )

    try:
        data = request.get_json()
        logger.info(f"Update data received for practice {practice_id}: {data}")

        # Get practice and changes
        practice, changes_tracked = practice_service.update(
            practice_id, data, current_user.user_id
        )

        if not practice:
            logger.warning(f"Practice with id {practice_id} not found for update")
            return jsonify({"error": "Not found"}), 404

        # Log activity only if there were actual changes
        if changes_tracked:
            try:
                activity_log_service.log_practice_update(
                    updated_by_user_id=current_user.user_id,
                    updated_by_username=current_user.username,
                    practice_id=practice_id,
                    changes_tracked=changes_tracked,
                )
                logger.info(
                    f"Activity logged for practice {practice_id} update with {len(changes_tracked)} changes"
                )
            except Exception as e:
                logger.error(f"Failed to log practice update: {str(e)}")
        else:
            logger.info(
                f"No changes made to practice {practice_id}, skipping activity log"
            )

        logger.info(f"Practice {practice_id} updated successfully")
        return jsonify(
            {
                "message": "Practice updated",
                "practice_id": practice.practiceid,
                "changes_made": len(changes_tracked) if changes_tracked else 0,
            }
        ), 200

    except Exception:
        logger.exception(f"Failed to update practice {practice_id}")
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/practice/<int:practice_id>", methods=["DELETE"])
@token_required
def delete_practice(practice_id):
    logger.info(f"Deleting practice ID: {practice_id}")
    deleted = practice_service.delete(practice_id)
    if not deleted:
        logger.warning("Delete failed: Practice not found")
        return jsonify({"error": "Not found"}), 404
    return jsonify({"message": "Practice deleted"})


@app.route("/api/insurance-providers", methods=["POST"])
@token_required
def create_insurance_provider(current_user):
    data = request.get_json()
    data["CreatedBy"] = current_user.user_id
    provider = insurance_provider_service.create(data)
    # 15. INSURANCE PROVIDER CREATION - Add in create_insurance_provider route
    # Add after successful provider creation:
    try:
        activity_log_service.log_user_activity(
            user_id=current_user.user_id,
            user_name=current_user.username,
            action=f"Insurance provider created: {data.get('insuranceprovidername', 'N/A')}",
            status="SUCCESS",
            activity_type_id=21,  # INS001 - Insurance provider created
            comments=f"Provider ID: {provider.insuranceproviderid}",
        )
    except Exception as e:
        logger.error(f"Failed to log insurance provider creation: {str(e)}")

    return jsonify(
        {"message": "Insurance provider created", "id": provider.insuranceproviderid}
    ), 201


@app.route("/api/insurance-providers", methods=["GET"])
@token_required
def get_all_insurance_providers(current_user):
    providers = insurance_provider_service.list_all()
    result = []
    for p in providers:
        item = {
            key: value
            for key, value in p.__dict__.items()
            if key != "_sa_instance_state"
        }
        item["status"] = "Active" if p.isactive else "Inactive"
        result.append(item)
    return jsonify(result)


@app.route("/api/insurance-providers/<int:provider_id>", methods=["GET"])
@token_required
def get_insurance_provider(provider_id, current_user):
    provider = insurance_provider_service.get(provider_id)
    if not provider:
        return jsonify({"error": "Not found"}), 404
    response = {
        key: value
        for key, value in provider.__dict__.items()
        if key != "_sa_instance_state"
    }
    response["status"] = "Active" if provider.isactive else "Inactive"
    return jsonify(response)


@app.route("/api/insurance-providers/<int:provider_id>", methods=["PUT"])
@token_required
def update_insurance_provider(current_user, provider_id):
    """Update insurance provider with change tracking"""
    logger.info(
        f"User {current_user.username} attempting to update insurance provider {provider_id}"
    )

    try:
        data = request.get_json()
        logger.info(
            f"Update data received for insurance provider {provider_id}: {data}"
        )

        # Convert status to isactive if needed
        status_str = data.get("status") or data.get("Status")
        if status_str:
            data["IsActive"] = True if status_str == "Active" else False

        # Get provider and changes
        provider, changes_tracked = insurance_provider_service.update_provider(
            provider_id, data, current_user.user_id
        )

        if not provider:
            logger.warning(
                f"Insurance provider with id {provider_id} not found for update"
            )
            return jsonify({"error": "Provider not found"}), 404

        # Log activity only if there were actual changes
        if changes_tracked:
            try:
                activity_log_service.log_insurance_provider_update(
                    updated_by_user_id=current_user.user_id,
                    updated_by_username=current_user.username,
                    provider_id=provider_id,
                    changes_tracked=changes_tracked,
                )
                logger.info(
                    f"Activity logged for insurance provider {provider_id} update with {len(changes_tracked)} changes"
                )
            except Exception as e:
                logger.error(f"Failed to log insurance provider update: {str(e)}")
        else:
            logger.info(
                f"No changes made to insurance provider {provider_id}, skipping activity log"
            )

        logger.info(f"Insurance provider {provider_id} updated successfully")
        return jsonify(
            {
                "message": "Provider details updated successfully",
                "provider_id": provider.insuranceproviderid,
                "changes_made": len(changes_tracked) if changes_tracked else 0,
            }
        ), 200

    except Exception:
        logger.exception(f"Failed to update insurance provider {provider_id}")
        return jsonify({"error": "Internal server error"}), 500


# ====================================================================
# SPREADSHEET UPLOAD ROUTE - NEW ADDITION
# ====================================================================


@app.route("/api/spread-sheet-upload", methods=["POST"])
@token_required
def upload_spreadsheet(current_user):
    """
    Upload and process spreadsheet for insurance verification
    Expects: practice_id and Excel file in form data
    """
    try:
        logger.info(
            f"=== Spreadsheet upload started by user: {current_user.username} (ID: {current_user.user_id}) ==="
        )

        # Validate request data
        if "practice_id" not in request.form:
            logger.warning("Upload failed: practice_id not provided")
            return jsonify({"error": "practice_id is required"}), 400

        if "file" not in request.files:
            logger.warning("Upload failed: no file provided")
            return jsonify({"error": "No file provided"}), 400

        # Get form data
        practice_id = request.form.get("practice_id")
        uploaded_file = request.files["file"]

        # Validate practice_id
        try:
            practice_id = int(practice_id)
            logger.info(f"Processing upload for practice ID: {practice_id}")
        except ValueError:
            logger.warning(f"Upload failed: invalid practice_id format: {practice_id}")
            return jsonify({"error": "Invalid practice_id format"}), 400

        # Validate file
        if uploaded_file.filename == "":
            logger.warning("Upload failed: no file selected")
            return jsonify({"error": "No file selected"}), 400

        # Check file extension
        allowed_extensions = {".xlsx", ".xls"}
        file_extension = os.path.splitext(uploaded_file.filename)[1].lower()
        if file_extension not in allowed_extensions:
            logger.warning(f"Upload failed: invalid file type: {file_extension}")
            return jsonify({"error": "Only Excel files (.xlsx, .xls) are allowed"}), 400

        logger.info(f"File validation passed: {uploaded_file.filename}")
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"Spreadsheet upload started: {uploaded_file.filename}",
                status="IN_PROGRESS",
                file_name=uploaded_file.filename,
                activity_type_id=33,  # SPR001 - Spreadsheet upload started
                comments=f"Practice ID: {practice_id}",
            )
        except Exception as e:
            logger.error(f"Failed to log spreadsheet upload start: {str(e)}")
        # Initialize service and process spreadsheet
        service = SpreadsheetProcessingService()
        result = service.process_spreadsheet(
            uploaded_file=uploaded_file,
            practice_id=practice_id,
            current_user=current_user,
        )

        if result["success"]:
            logger.info("=== Spreadsheet processing completed successfully ===")
            logger.info(f"Patients processed: {result['patients_processed']}")
            logger.info(f"Verifications created: {result['verifications_created']}")
            logger.info(f"Patients skipped: {result['patients_skipped']}")
            logger.info(f"Patients existing: {result['patients_existing']}")
            try:
                activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Spreadsheet processing completed: {uploaded_file.filename}",
                    status="SUCCESS",
                    file_name=uploaded_file.filename,
                    fileuploadid=result.get("file_upload_id"),
                    activity_type_id=45,  # SPR013 - Spreadsheet processing completed
                    comments=f"Patients: {result['patients_processed']}, Verifications: {result['verifications_created']}, Skipped: {result['patients_skipped']}",
                )
            except Exception as e:
                logger.error(
                    f"Failed to log spreadsheet processing completion: {str(e)}"
                )

            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "patients_processed": result["patients_processed"],
                    "verifications_created": result["verifications_created"],
                    "patients_skipped": result["patients_skipped"],
                    "patients_existing": result["patients_existing"],
                    "error_report_file": result.get("error_report_file"),
                }
            ), 200
        else:
            logger.error(f"Spreadsheet processing failed: {result['message']}")
            # Add after failed processing:
            try:
                activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Spreadsheet processing failed: {uploaded_file.filename}",
                    status="FAILED",
                    file_name=uploaded_file.filename,
                    activity_type_id=46,  # SPR014 - Spreadsheet processing failed
                    comments=f"Error: {result['message']}",
                )
            except Exception as e:
                logger.error(f"Failed to log spreadsheet processing failure: {str(e)}")
            return jsonify({"success": False, "error": result["message"]}), 500

    except Exception as e:
        logger.error(f"Unexpected error in spreadsheet upload: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {"success": False, "error": "Internal server error during file processing"}
        ), 500


@app.route("/api/file-uploads/history/<int:practice_id>", methods=["GET"])
@token_required
def get_file_upload_history(current_user, practice_id):
    """Get file upload history for a practice"""
    try:
        logger.info(f"Fetching file upload history for practice {practice_id}")

        # Get file uploads with patient data
        file_uploads = (
            db.session.query(FileUpload)
            .filter_by(
                # Add practice filter if your FileUpload model has practice_id
            )
            .order_by(FileUpload.createddate.desc())
            .all()
        )

        history_data = []
        for upload in file_uploads:
            # Get patients for this upload (you may need to adjust the relationship)
            patients = (
                db.session.query(EligibilityVerification)
                .filter_by(
                    # Link to the upload somehow - you may need to add a field
                )
                .all()
            )

            patient_list = []
            for patient in patients:
                patient_data = {
                    "id": str(patient.verificationid),
                    "name": f"{patient.summaryfirstname} {patient.summarylastname}",
                    "dob": patient.summarydob.isoformat()
                    if patient.summarydob
                    else None,
                    "insurance": patient.summarycarrier,
                    "status": patient.currentstatus,
                    "details": {
                        "fullName": f"{patient.summaryfirstname} {patient.summarylastname}",
                        "dateOfBirth": patient.summarydob.isoformat()
                        if patient.summarydob
                        else None,
                        "insuranceProvider": patient.summarycarrier,
                        "address": "",  # Get from verification values
                        "subscriberName": "",  # Get from verification values
                        "relationship": "",  # Get from verification values
                        "idNumber": "",  # Get from verification values
                        "insuranceTel": "",  # Get from verification values
                    },
                }
                patient_list.append(patient_data)

            file_data = {
                "id": upload.fileuploadid,
                "filename": upload.uploadfilename,
                "uploadDate": upload.createddate.isoformat(),
                "patientsProcessed": len(patient_list),
                "patientsSkipped": 0,  # You may need to track this
                "fileType": upload.uploadfiletype,
                "patients": patient_list,
            }
            history_data.append(file_data)

        return jsonify(history_data), 200

    except Exception as e:
        logger.error(f"Error fetching file upload history: {str(e)}")
        return jsonify({"message": f"Failed to fetch file history: {str(e)}"}), 500


@app.route("/api/eligibility-verifications", methods=["GET"])
@token_required
def get_eligibility_verifications(current_user):
    """Get eligibility verifications with role-based filtering"""
    try:
        logger.info(
            f"=== Eligibility verifications requested by user: {current_user.username} (role: {current_user.user_role}) ==="
        )

        # Get query parameters
        practice_id = request.args.get("practice_id", type=int)
        status_filter = request.args.get("status", "all")
        search_term = request.args.get("search", "").strip()
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 50, type=int)
        sort_by = request.args.get("sort_by", "verificationid")
        sort_order = request.args.get("sort_order", "desc")

        logger.info(
            f"Query params - Practice: {practice_id}, Status: {status_filter}, Search: '{search_term}', Page: {page}"
        )

        # Get verifications from service with role-based access control
        result = eligibility_verification_service.get_verifications(
            tenant_id=current_user.tenant_id,
            current_user=current_user,  # NEW: Pass current_user for access control
            practice_id=practice_id,
            status_filter=status_filter,
            search_term=search_term,
            page=page,
            per_page=per_page,
            sort_by=sort_by,
            sort_order=sort_order,
        )

        logger.info(
            f"Retrieved {len(result['verifications'])} verifications for user {current_user.username}"
        )

        return jsonify(
            {
                "success": True,
                "data": result["verifications"],
                "pagination": result["pagination"],
                "message": f"Retrieved {len(result['verifications'])} verifications",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error in eligibility verifications: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid request parameters"}
        ), 400

    except Exception as e:
        logger.error(f"Error retrieving eligibility verifications: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve eligibility verifications",
            }
        ), 500


@app.route("/api/eligibility-verifications/<int:verification_id>", methods=["GET"])
@token_required
def get_eligibility_verification(current_user, verification_id):
    """Get a specific eligibility verification by ID with access control"""
    try:
        logger.info(
            f"=== Eligibility verification {verification_id} requested by user: {current_user.username} ==="
        )

        # Get verification from service with role-based access control
        verification = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,  # NEW: Pass current_user for access control
        )

        if not verification:
            logger.warning(
                f"Verification {verification_id} not found or access denied for user {current_user.username}"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found or access denied",
                    "message": f"Eligibility verification {verification_id} not found or you do not have access to view it",
                }
            ), 404

        logger.info(
            f"Retrieved verification {verification_id}: {verification['evNumber']}"
        )

        return jsonify(
            {
                "success": True,
                "data": verification,
                "message": f"Retrieved verification {verification['evNumber']}",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error for verification {verification_id}: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid request parameters"}
        ), 400

    except Exception as e:
        logger.error(f"Error retrieving verification {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve verification {verification_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/form-data", methods=["PUT"]
)
@token_required
def save_verification_form_data(current_user, verification_id):
    """Save form field values for a verification in SEPARATE COLUMNS WITH CHANGE TRACKING"""
    try:
        logger.info(
            f"=== Form data save requested for verification {verification_id} by user: {current_user.username} ==="
        )

        data = request.get_json()
        if not data or "field_values" not in data:
            return jsonify(
                {
                    "success": False,
                    "error": "Field values are required",
                    "message": "Please provide field values to save",
                }
            ), 400

        field_values = data["field_values"]
        logger.info(f"Saving {len(field_values)} field values WITH CHANGE TRACKING")

        # ?? CHANGE THIS LINE - Use the tracking method instead
        result = (
            eligibility_verification_service.save_verification_form_data_with_tracking(
                verification_id=verification_id,
                tenant_id=current_user.tenant_id,
                field_values=field_values,  # Note: this method expects 'field_values'
                updated_by_user_id=current_user.user_id,
                current_user=current_user,
            )
        )

        if not result:
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found",
                    "message": f"Eligibility verification {verification_id} not found",
                }
            ), 404

        logger.info(
            f" Form data saved WITH CHANGE TRACKING - {result.get('changes_logged', 0)} changes logged"
        )
        # 17. FORM DATA SAVE - Add in save_verification_form_data route
        # Add after successful form save:
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"EV {verification_id} form data updated",
                status="SUCCESS",
                activity_type_id=53,  # EV007 - EV values updated
                comments=f"Fields updated: {result.get('fields_updated', 0)}, Changes logged: {result.get('changes_logged', 0)}",
            )
        except Exception as e:
            logger.error(f"Failed to log form data save: {str(e)}")
        return jsonify(
            {
                "success": True,
                "message": f"Form data saved successfully with {result.get('changes_logged', 0)} changes tracked",
                "data": {
                    "verification_id": verification_id,
                    "fields_updated": result.get("fields_updated", 0),
                    "fields_created": result.get("fields_created", 0),
                    "changes_logged": result.get(
                        "changes_logged", 0
                    ),  # This should now show actual count
                    "total_fields": result.get("total_fields", 0),
                    "updated_by": current_user.username,
                    "storage_method": "separate_columns_with_tracking",
                },
            }
        ), 200

    except Exception as e:
        logger.error(f" Error saving form data: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to save form data for verification {verification_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/change-history",
    methods=["GET"],
)
@token_required
def get_verification_change_history(current_user, verification_id):
    """Get ALL change history for verification (Global History)"""
    try:
        logger.info(
            f"=== Global change history requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Get ALL change history (no field_id or question_id specified)
        result = eligibility_verification_service.get_field_change_history(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
            practicefield_id=None,  # No specific field
            question_id=None,  # No specific question
        )

        if not result:
            logger.warning(
                f"Verification {verification_id} not found for change history"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found",
                    "message": f"Eligibility verification {verification_id} not found",
                }
            ), 404

        logger.info(
            f"Global change history retrieved successfully - {result['total_changes']} entries"
        )
        return jsonify(
            {
                "success": True,
                "message": f"Global change history retrieved with {result['total_changes']} entries",
                "data": result,
            }
        ), 200

    except Exception as e:
        logger.error(
            f"Error retrieving global change history for verification {verification_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve change history for verification {verification_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/form-structure",
    methods=["GET"],
)
@token_required
def get_verification_form_structure(current_user, verification_id):
    """
    Get dynamic form structure for a specific verification with access control
    """
    try:
        logger.info(
            f"=== Form structure requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Get form structure from service with role-based access control
        result = eligibility_verification_service.get_verification_form_structure(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,  # NEW: Pass current_user for access control
        )

        logger.info(
            f"Form structure retrieved successfully - {result['field_count']} fields in {len(result['sections'])} sections"
        )
        return jsonify(
            {
                "success": True,
                "data": result,
                "message": f"Form structure retrieved with {result['field_count']} fields",
            }
        ), 200

    except ValueError as e:
        logger.warning(
            f"Validation error for form structure {verification_id}: {str(e)}"
        )
        return jsonify(
            {
                "success": False,
                "error": str(e),
                "message": "Access denied or invalid request parameters",
            }
        ), 400

    except Exception as e:
        logger.error(f"Error retrieving form structure {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve form structure for verification {verification_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/status", methods=["PUT"]
)
@token_required
def update_verification_status(current_user, verification_id):
    """Update verification status"""
    try:
        logger.info(
            f"=== Status update for verification {verification_id} by user: {current_user.username} ==="
        )

        data = request.get_json()
        if not data or "status" not in data:
            logger.warning(f"No status provided for verification {verification_id}")
            return jsonify(
                {
                    "success": False,
                    "error": "Status is required",
                    "message": "Please provide a valid status",
                }
            ), 400

        new_status = data["status"]
        logger.info(f"Updating verification {verification_id} to status: {new_status}")

        # Update through service
        updated_verification = (
            eligibility_verification_service.update_verification_status(
                verification_id=verification_id,
                tenant_id=current_user.tenant_id,
                new_status=new_status,
                updated_by_user_id=current_user.user_id,
                current_user=current_user,  # FIXED: Added current_user parameter
            )
        )

        if not updated_verification:
            logger.warning(f"Verification {verification_id} not found for update")
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found",
                    "message": f"Eligibility verification {verification_id} not found",
                }
            ), 404

        logger.info(f"Verification {verification_id} status updated to: {new_status}")
        # Add after successful status update:
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"EV {verification_id} status changed to {new_status}",
                status="SUCCESS",
                activity_type_id=54,  # EV008 - EV status changed
                comments=f"Status updated from previous to {new_status}",
            )
        except Exception as e:
            logger.error(f"Failed to log EV status update: {str(e)}")
        return jsonify(
            {
                "success": True,
                "message": f"Verification status updated to {new_status}",
                "data": {
                    "verification_id": verification_id,
                    "new_status": new_status,
                    "updated_by": current_user.username,
                },
            }
        ), 200

    except ValueError as e:
        logger.warning(
            f"Validation error updating verification {verification_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid status value"}
        ), 400

    except Exception as e:
        logger.error(f"Error updating verification {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to update verification {verification_id}",
            }
        ), 500


@app.route("/api/eligibility-verifications/<int:verification_id>", methods=["GET"])
@token_required
def get_verification_by_id(current_user, verification_id):
    try:
        logger.info(
            f"=== Verification details requested for {verification_id} by user: {current_user.username} ==="
        )

        result = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if result is None:
            logger.warning(f"Verification {verification_id} not found")
            return jsonify(
                {"success": False, "error": "Verification not found or access denied"}
            ), 404

        logger.info(
            f"Verification details retrieved successfully for {verification_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": result,
                "message": "Verification retrieved successfully",
            }
        )

    except Exception as e:
        logger.error(f"Error retrieving verification {verification_id}: {str(e)}")
        return jsonify(
            {"success": False, "error": f"Failed to retrieve verification: {str(e)}"}
        ), 500


@app.route("/api/eligibility-verifications/practices", methods=["GET"])
@token_required
def get_practices_for_verifications(current_user):
    """Get all practices for eligibility verification filtering"""
    try:
        logger.info(
            f"=== Practices requested for verifications by user: {current_user.username} ==="
        )

        # Get practices from service
        practices = eligibility_verification_service.get_practices(
            current_user.tenant_id
        )

        logger.info(
            f"Retrieved {len(practices)} practices for tenant {current_user.tenant_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": practices,
                "message": f"Retrieved {len(practices)} practices",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving practices: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve practices",
            }
        ), 500


@app.route("/api/eligibility-verifications/practice/<int:practice_id>", methods=["GET"])
@token_required
def get_verifications_by_practice(current_user, practice_id):
    """Get all verifications for a specific practice"""
    try:
        logger.info(
            f"=== Verifications for practice {practice_id} requested by user: {current_user.username} ==="
        )

        # Get query parameters
        status_filter = request.args.get("status", "all")
        search_term = request.args.get("search", "").strip()
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 50, type=int)

        # Get verifications from service
        result = eligibility_verification_service.get_verifications(
            tenant_id=current_user.tenant_id,
            practice_id=practice_id,
            status_filter=status_filter,
            search_term=search_term,
            page=page,
            per_page=per_page,
        )

        logger.info(
            f"Retrieved {len(result['verifications'])} verifications for practice {practice_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": result["verifications"],
                "pagination": result["pagination"],
                "message": f"Retrieved {len(result['verifications'])} verifications for practice",
            }
        ), 200

    except Exception as e:
        logger.error(
            f"Error retrieving verifications for practice {practice_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve verifications for practice {practice_id}",
            }
        ), 500


@app.route("/api/eligibility-verifications/statistics", methods=["GET"])
@token_required
def get_verification_statistics(current_user):
    """Get verification statistics for dashboard"""
    try:
        logger.info(
            f"=== Verification statistics requested by user: {current_user.username} ==="
        )

        # Get query parameters
        practice_id = request.args.get("practice_id", type=int)

        # Get statistics from service
        stats = eligibility_verification_service.get_verification_statistics(
            tenant_id=current_user.tenant_id, practice_id=practice_id
        )

        logger.info(
            f"Retrieved statistics: {stats['total_verifications']} total verifications"
        )

        return jsonify(
            {
                "success": True,
                "data": stats,
                "message": "Statistics retrieved successfully",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving verification statistics: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve verification statistics",
            }
        ), 500


# Additional utility routes


@app.route("/api/eligibility-verifications/status-options", methods=["GET"])
@token_required
def get_status_options(current_user):
    """Get available status options for verifications"""
    try:
        logger.info(
            f"=== Status options requested by user: {current_user.username} ==="
        )

        status_options = [
            {"value": "Open", "label": "Open"},
            {"value": "Closed", "label": "Closed"},
            {"value": "QC Sign Off", "label": "QC Sign Off"},
            {"value": "In Progress", "label": "In Progress"},
            {"value": "Ready For QC", "label": "Ready For QC"},
            {"value": "QC Review in Progress", "label": "QC Review in Progress"},
            {"value": "QC Reject", "label": "QC Reject"},
            {"value": "Pending", "label": "Pending"},
        ]

        return jsonify(
            {
                "success": True,
                "data": status_options,
                "message": "Status options retrieved successfully",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving status options: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve status options",
            }
        ), 500


# ====================================================================
# NEW ELIGIBILITY VERIFICATION FORM STRUCTURE ROUTES
# ====================================================================


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/form-data", methods=["GET"]
)
@token_required
def get_verification_form_data(current_user, verification_id):
    """
    Get current form field values for a verification
    Returns field values with metadata
    """
    try:
        logger.info(
            f"=== Form data requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Get form structure (which includes current values)
        result = eligibility_verification_service.get_verification_form_structure(
            verification_id=verification_id, tenant_id=current_user.tenant_id
        )

        # Extract just the field values for simpler response
        field_values = {}
        for section_name, fields in result["sections"].items():
            for field in fields:
                field_values[field["practicefieldid"]] = {
                    "value": field["current_value"],
                    "fieldname": field["fieldname"],
                    "is_manually_entered": field["is_manually_entered"],
                    "source": field["source"],
                    "last_updated": field["last_updated"],
                }

        logger.info(
            f"Form data retrieved successfully - {len(field_values)} field values"
        )

        return jsonify(
            {
                "success": True,
                "data": {
                    "verification_id": verification_id,
                    "field_values": field_values,
                    "values_count": len(field_values),
                },
                "message": f"Form data retrieved with {len(field_values)} field values",
            }
        ), 200

    except ValueError as e:
        logger.warning(
            f"Validation error getting form data {verification_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid request parameters"}
        ), 400

    except Exception as e:
        logger.error(f"Error retrieving form data {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve form data for verification {verification_id}",
            }
        ), 500


@app.route("/api/practices/<int:practice_id>/verification-fields", methods=["GET"])
@token_required
def get_practice_verification_fields(current_user, practice_id):
    """
    Get practice-specific verification fields
    Returns fields organized by section
    """
    try:
        logger.info(
            f"=== Practice fields requested for practice {practice_id} by user: {current_user.username} ==="
        )

        # Get fields from DAO directly (could also go through service)
        fields = eligibility_verification_service.dao.get_practice_verification_fields(
            practice_id=practice_id, tenant_id=current_user.tenant_id
        )

        # Organize by section
        sections = {}
        for field in fields:
            section_name = field["section"] or "General"
            if section_name not in sections:
                sections[section_name] = []
            sections[section_name].append(field)

        # Sort fields within each section
        for section_name, section_fields in sections.items():
            section_fields.sort(key=lambda x: x["displayorder"])

        logger.info(
            f"Practice fields retrieved successfully - {len(fields)} fields in {len(sections)} sections"
        )

        return jsonify(
            {
                "success": True,
                "data": {
                    "practice_id": practice_id,
                    "sections": sections,
                    "field_count": len(fields),
                    "section_count": len(sections),
                },
                "message": f"Practice fields retrieved with {len(fields)} fields",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving practice fields {practice_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to retrieve practice fields for practice {practice_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/assignment", methods=["PUT"]
)
@token_required
def update_verification_assignment(current_user, verification_id):
    """Update verification assignment"""
    try:
        logger.info(
            f"=== Assignment update requested for verification {verification_id} by user: {current_user.username} ==="
        )

        data = request.get_json()
        if not data or "assigned_to" not in data:
            logger.warning(
                f"No assigned_to provided for verification {verification_id}"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "assigned_to is required",
                    "message": "Please provide an assignee",
                }
            ), 400

        assigned_to = data["assigned_to"]
        logger.info(
            f"Updating assignment for verification {verification_id} to: {assigned_to}"
        )

        # Update assignment through eligibility service
        result = eligibility_verification_service.update_verification_assignment(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            assigned_to=assigned_to,
            assigned_by_user_id=current_user.user_id,
        )

        if not result:
            logger.warning(
                f"Verification {verification_id} not found for assignment update"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found",
                    "message": f"Eligibility verification {verification_id} not found",
                }
            ), 404

        logger.info(
            f"Assignment updated successfully for verification {verification_id}"
        )

        return jsonify(
            {
                "success": True,
                "message": "Assignment updated successfully",
                "data": {
                    "verification_id": verification_id,
                    "assigned_to": assigned_to,
                    "assigned_by": current_user.username,
                },
            }
        ), 200

    except ValueError as e:
        logger.warning(
            f"Validation error updating assignment for verification {verification_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid assignment data"}
        ), 400

    except Exception as e:
        logger.error(
            f"Error updating assignment for verification {verification_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to update assignment for verification {verification_id}",
            }
        ), 500


@app.route("/api/users/assignment-roles", methods=["GET"])
@token_required
def get_assignment_users(current_user):
    """
    Get all active users for assignment roles (Day Shift Executive, Night Shift Lead, etc.)
    Returns users grouped by role for the current user's tenant
    """
    try:
        logger.info(
            f"=== Getting assignment users for user: {current_user.username} (tenant: {current_user.tenant_id}) ==="
        )

        # Get assignment users from service
        result = assignment_service.get_assignment_users(current_user.tenant_id)

        return jsonify(
            {
                "success": True,
                "data": result["users_by_role"],
                "message": f"Retrieved {result['total_users']} assignment users for {result['roles_count']} roles",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error getting assignment users: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve assignment users",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/assign", methods=["PUT"]
)
@token_required
def assign_verification(current_user, verification_id):
    """
    Assign a verification to a specific employee
    """
    try:
        logger.info(
            f"=== Assignment request for verification {verification_id} by user: {current_user.username} ==="
        )

        # Get request data
        data = request.get_json()
        if not data or "assigned_to_emp_id" not in data:
            logger.warning(
                f"No assigned_to_emp_id provided for verification {verification_id}"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "assigned_to_emp_id is required",
                    "message": "Please provide the employee ID to assign to",
                }
            ), 400

        assigned_to_emp_id = data["assigned_to_emp_id"]

        logger.info(
            f"Assigning verification {verification_id} to employee {assigned_to_emp_id}"
        )

        # Perform assignment through service
        result = assignment_service.assign_verification(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            assigned_to_emp_id=assigned_to_emp_id,
            assigned_by_user_id=current_user.user_id,
        )

        logger.info(
            f"Verification {verification_id} successfully assigned to {result['assigned_to']['name']}"
        )
        # 8. VERIFICATION ASSIGNMENT - Add in assign_verification route
        # Add after successful assignment:
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"EV {verification_id} assigned to employee {assigned_to_emp_id}",
                status="SUCCESS",
                activity_type_id=55,  # EV009 - EV assigned to user
                comments=f"Verification assigned to {result['assigned_to']['name']}",
            )
        except Exception as e:
            logger.error(f"Failed to log EV assignment: {str(e)}")
        return jsonify(
            {
                "success": True,
                "message": f"Verification successfully assigned to {result['assigned_to']['name']}",
                "data": {
                    "verification_id": verification_id,
                    "assigned_to": result["assigned_to"],
                    "assigned_by": {
                        "user_id": current_user.user_id,
                        "name": current_user.username,
                    },
                    "assignment_date": datetime.now(timezone.utc).isoformat(),
                },
            }
        ), 200

    except ValueError as e:
        logger.warning(
            f"Validation error assigning verification {verification_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid assignment data"}
        ), 400

    except Exception as e:
        logger.error(f"Error assigning verification {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to assign verification {verification_id}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/fields/<int:field_id>/history",
    methods=["GET"],
)
@token_required
def get_field_change_history(current_user, verification_id, field_id):
    """Get change history for a specific field or question"""
    try:
        logger.info(
            f"=== Field change history requested for verification {verification_id}, field {field_id} by user: {current_user.username} ==="
        )

        # Check if this is a question request (field_id might be question_id)
        question_id = request.args.get("question_id", type=int)

        if question_id:
            # This is a question history request
            logger.info(f"Fetching history for question {question_id}")
            result = eligibility_verification_service.get_field_change_history(
                verification_id=verification_id,
                tenant_id=current_user.tenant_id,
                current_user=current_user,
                practicefield_id=None,
                question_id=question_id,  # NEW: Pass question_id
            )
        else:
            # This is a regular field history request
            logger.info(f"Fetching history for field {field_id}")
            result = eligibility_verification_service.get_field_change_history(
                verification_id=verification_id,
                tenant_id=current_user.tenant_id,
                current_user=current_user,
                practicefield_id=field_id,  # FIXED: Use practicefield_id parameter
                question_id=None,
            )

        if not result:
            logger.warning(
                f"Verification {verification_id} not found for field change history"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found",
                    "message": f"Eligibility verification {verification_id} not found",
                }
            ), 404

        history_type = result.get("history_type", "field")
        logger.info(
            f"Field change history retrieved successfully - {result['total_changes']} entries for {history_type} {question_id or field_id}"
        )

        return jsonify(
            {
                "success": True,
                "message": f"{history_type.title()} change history retrieved with {result['total_changes']} entries",
                "data": {
                    "verification_id": verification_id,
                    "field_id": field_id,
                    "question_id": question_id,
                    "change_history": result["change_history"],
                    "total_changes": result["total_changes"],
                    "history_type": history_type,
                },
            }
        ), 200

    except Exception as e:
        logger.error(
            f"Error retrieving field change history for verification {verification_id}, field {field_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve field change history",
            }
        ), 500


# Add these routes to your app.py file following your existing pattern


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/assignment-history",
    methods=["GET"],
)
@token_required
def get_verification_assignment_history(current_user, verification_id):
    """Get assignment history for a specific verification record"""
    try:
        logger.info(
            f"=== Assignment history requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Use the service layer
        result = eligibility_verification_service.get_assignment_history(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        logger.info(
            f"Successfully retrieved {result['total_assignments']} assignment history entries"
        )

        return jsonify(
            {
                "success": True,
                "data": result,
                "message": f"Assignment history retrieved for verification {verification_id}",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error getting assignment history: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid request parameters"}
        ), 400

    except Exception as e:
        logger.error(
            f"Error getting assignment history for verification {verification_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get assignment history",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/qc-reject", methods=["POST"]
)
@token_required
def qc_reject_verification(current_user, verification_id):
    """QC Reject a verification and reassign to another user"""
    try:
        logger.info(
            f"=== QC Reject requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Check if user is QC
        if current_user.user_role != "Quality Control":
            logger.warning(
                f"Access denied for user {current_user.username}: not a QC user"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Access denied",
                    "message": "Only Quality Control users can reject records",
                }
            ), 403

        data = request.get_json()
        assigned_to_emp_id = data.get("assigned_to_emp_id")

        if not assigned_to_emp_id:
            logger.warning("No assigned_to_emp_id provided in QC reject request")
            return jsonify(
                {
                    "success": False,
                    "error": "Missing data",
                    "message": "Please provide assigned_to_emp_id",
                }
            ), 400

        logger.info(
            f"QC rejecting verification {verification_id} and reassigning to employee {assigned_to_emp_id}"
        )

        # Use the service layer
        result = eligibility_verification_service.qc_reject_and_reassign(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            assigned_to_emp_id=assigned_to_emp_id,
            current_user=current_user,
        )

        logger.info(
            f"QC reject and reassignment completed successfully: {result['message']}"
        )
        # Add after successful QC reject:
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"QC rejected EV {verification_id} and reassigned",
                status="SUCCESS",
                activity_type_id=57,  # EV011 - Eligibility verification rejected
                comments=f"QC rejected and reassigned to employee {assigned_to_emp_id}",
            )
        except Exception as e:
            logger.error(f"Failed to log QC reject: {str(e)}")
        return jsonify(
            {"success": True, "data": result, "message": result["message"]}
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error in QC reject: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Validation error"}
        ), 403 if "Access denied" in str(e) else 400

    except Exception as e:
        logger.error(f"Error in QC reject for verification {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to QC reject and reassign verification",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/mark-in-progress",
    methods=["POST"],
)
@token_required
def mark_verification_in_progress(current_user, verification_id):
    """Mark verification as In Progress when the newly assigned user opens it"""
    try:
        logger.info(
            f"=== Mark in progress requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Use the service layer
        result = eligibility_verification_service.mark_verification_in_progress(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if result["status_updated"]:
            logger.info(f"Verification {verification_id} status updated to In Progress")
        else:
            logger.info(
                f"Verification {verification_id} status was already {result['new_status']}, no update needed"
            )

        return jsonify(
            {
                "success": True,
                "data": result,
                "message": "Verification status processed successfully",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error marking verification in progress: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Validation error"}
        ), 400

    except Exception as e:
        logger.error(
            f"Error marking verification {verification_id} in progress: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to update verification status",
            }
        ), 500


@app.route("/api/pdf-processing/scheduler/start", methods=["POST"])
@token_required
def start_pdf_scheduler(current_user):
    """Start the PDF processing scheduler with enhanced input type support"""
    try:
        logger.info(
            f"=== PDF Scheduler start requested by user: {current_user.username} ==="
        )

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        result = pdf_scheduler_service.start()

        if result["success"]:
            logger.info("PDF Processing Scheduler started successfully")
            return jsonify(result), 200
        else:
            logger.error(f"Failed to start scheduler: {result['message']}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error starting PDF scheduler: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to start scheduler",
            }
        ), 500


@app.route("/api/pdf-processing/scheduler/stop", methods=["POST"])
@token_required
def stop_pdf_scheduler(current_user):
    """Stop the PDF processing scheduler"""
    try:
        logger.info(
            f"=== PDF Scheduler stop requested by user: {current_user.username} ==="
        )

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        result = pdf_scheduler_service.stop()

        if result["success"]:
            logger.info("PDF Processing Scheduler stopped successfully")
            return jsonify(result), 200
        else:
            logger.error(f"Failed to stop scheduler: {result['message']}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error stopping PDF scheduler: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to stop scheduler",
            }
        ), 500


@app.route("/api/pdf-processing/scheduler/status", methods=["GET"])
@token_required
def get_pdf_scheduler_status(current_user):
    """Get PDF processing scheduler status with enhanced details"""
    try:
        logger.info(
            f"=== PDF Scheduler status requested by user: {current_user.username} ==="
        )

        result = pdf_scheduler_service.get_status()

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get scheduler status: {result.get('error')}")
            return jsonify(result), 500

    except Exception as e:
        logger.error(f"Error getting PDF scheduler status: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get scheduler status",
            }
        ), 500


@app.route("/api/pdf-processing/batch/manual", methods=["POST"])
@token_required
def trigger_manual_batch(current_user):
    """Manually trigger a single batch processing cycle"""
    try:
        logger.info(
            f"=== Manual batch processing requested by user: {current_user.username} ==="
        )

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        result = pdf_scheduler_service.process_manual_batch()

        if result["success"]:
            logger.info("Manual batch processing completed successfully")
            return jsonify(result), 200
        else:
            logger.error(f"Manual batch processing failed: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error in manual batch processing: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to process manual batch",
            }
        ), 500


@app.route("/api/pdf-processing/statistics", methods=["GET"])
@token_required
def get_pdf_processing_statistics(current_user):
    """Get comprehensive PDF processing statistics"""
    try:
        logger.info(
            f"=== PDF Processing statistics requested by user: {current_user.username} ==="
        )

        # Get query parameters
        provider = request.args.get("provider")
        input_type = request.args.get("input_type")

        if provider or input_type:
            # Get specific provider/input type status
            result = pdf_scheduler_service.get_enhanced_provider_status(
                provider, input_type
            )
        else:
            # Get overall statistics
            result = pdf_scheduler_service.get_enhanced_provider_status()

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get statistics: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error getting PDF processing statistics: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get statistics",
            }
        ), 500


@app.route("/api/pdf-processing/batches", methods=["GET"])
@token_required
def get_recent_batches(current_user):
    """Get recent batch information"""
    try:
        logger.info(
            f"=== Recent batches requested by user: {current_user.username} ==="
        )

        # Get query parameters
        limit = request.args.get("limit", 10, type=int)

        result = pdf_scheduler_service.get_recent_batches(limit)

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get recent batches: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error getting recent batches: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get recent batches",
            }
        ), 500


@app.route("/api/pdf-processing/batches/<int:batch_id>", methods=["GET"])
@token_required
def get_batch_details(current_user, batch_id):
    """Get detailed information about a specific batch"""
    try:
        logger.info(
            f"=== Batch details for {batch_id} requested by user: {current_user.username} ==="
        )

        result = pdf_scheduler_service.get_batch_details(batch_id)

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get batch details: {result.get('error')}")
            return jsonify(result), 404 if "not found" in result.get(
                "error", ""
            ).lower() else 400

    except Exception as e:
        logger.error(f"Error getting batch details for {batch_id}: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get batch details for batch {batch_id}",
            }
        ), 500


@app.route("/api/pdf-processing/cleanup", methods=["POST"])
@token_required
def cleanup_old_batches(current_user):
    """Clean up old batch folders"""
    try:
        logger.info(f"=== Batch cleanup requested by user: {current_user.username} ===")

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        # Get query parameters
        data = request.get_json() or {}
        days_old = data.get("days_old", 30)

        result = pdf_scheduler_service.cleanup_old_batches(days_old)

        if result["success"]:
            logger.info(f"Batch cleanup completed: {result['message']}")
            return jsonify(result), 200
        else:
            logger.error(f"Batch cleanup failed: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error during batch cleanup: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to cleanup old batches",
            }
        ), 500


@app.route("/api/pdf-processing/configuration", methods=["GET"])
@token_required
def get_pdf_processing_configuration(current_user):
    """Get current PDF processing configuration"""
    try:
        logger.info(f"=== Configuration requested by user: {current_user.username} ===")

        result = pdf_scheduler_service.get_configuration_summary()

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get configuration: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error getting configuration: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get configuration",
            }
        ), 500


@app.route("/api/pdf-processing/test-connections", methods=["POST"])
@token_required
def test_pdf_processing_connections(current_user):
    """Test API connections for all input type and provider combinations"""
    try:
        logger.info(
            f"=== Connection test requested by user: {current_user.username} ==="
        )

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        # Test all combinations
        test_results = (
            pdf_scheduler_service.processing_service.test_provider_connections()
        )

        # Analyze results
        total_combinations = len(test_results)
        successful_combinations = len([r for r in test_results if r["success"]])
        failed_combinations = [
            f"{r['input_type']}/{r['provider']}"
            for r in test_results
            if not r["success"]
        ]

        result = {
            "success": True,
            "message": f"Connection test completed: {successful_combinations}/{total_combinations} successful",
            "data": {
                "total_combinations": total_combinations,
                "successful_combinations": successful_combinations,
                "failed_combinations": failed_combinations,
                "test_results": test_results,
                "all_successful": len(failed_combinations) == 0,
            },
        }

        return jsonify(result), 200

    except Exception as e:
        logger.error(f"Error testing connections: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to test connections",
            }
        ), 500


@app.route("/api/pdf-processing/statistics/provider/<provider>", methods=["GET"])
@token_required
def get_provider_statistics(current_user, provider):
    """Get statistics for a specific provider"""
    try:
        logger.info(
            f"=== Provider statistics for {provider} requested by user: {current_user.username} ==="
        )

        result = pdf_scheduler_service.get_enhanced_provider_status(provider)

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get provider statistics: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error getting provider statistics for {provider}: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get statistics for provider {provider}",
            }
        ), 500


@app.route("/api/pdf-processing/statistics/input-type/<input_type>", methods=["GET"])
@token_required
def get_input_type_statistics(current_user, input_type):
    """Get statistics for a specific input type"""
    try:
        logger.info(
            f"=== Input type statistics for {input_type} requested by user: {current_user.username} ==="
        )

        result = pdf_scheduler_service.get_enhanced_provider_status(None, input_type)

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get input type statistics: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(f"Error getting input type statistics for {input_type}: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get statistics for input type {input_type}",
            }
        ), 500


@app.route(
    "/api/pdf-processing/statistics/combination/<input_type>/<provider>",
    methods=["GET"],
)
@token_required
def get_combination_statistics(current_user, input_type, provider):
    """Get statistics for a specific input type and provider combination"""
    try:
        logger.info(
            f"=== Combination statistics for {input_type}/{provider} requested by user: {current_user.username} ==="
        )

        result = pdf_scheduler_service.get_enhanced_provider_status(
            provider, input_type
        )

        if result["success"]:
            return jsonify(result), 200
        else:
            logger.error(f"Failed to get combination statistics: {result.get('error')}")
            return jsonify(result), 400

    except Exception as e:
        logger.error(
            f"Error getting combination statistics for {input_type}/{provider}: {str(e)}"
        )
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get statistics for combination {input_type}/{provider}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/pdf/generate",
    methods=["POST"],
)
@token_required
def generate_verification_pdf_enhanced(current_user, verification_id):
    """
    ENHANCED: Generate filled PDF using stored template for a verification with advanced processing
    Integrates sophisticated PDF processing from Insurance Verification system
    """
    try:
        logger.info(
            f"=== ENHANCED PDF generation requested for verification {verification_id} by user: {current_user.username} ==="
        )

        data = request.get_json()
        practice_id = data.get("practice_id")

        if not practice_id:
            return jsonify(
                {
                    "success": False,
                    "error": "practice_id is required",
                    "message": "Please provide practice_id in request body",
                }
            ), 400

        # Check if user has access to this verification (keep existing security)
        verification = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if not verification:
            return jsonify(
                {
                    "success": False,
                    "error": "Verification not found or access denied",
                    "message": f"Verification {verification_id} not found or you do not have access",
                }
            ), 404

        # ENHANCED: Generate PDF with advanced processing capabilities
        result = pdf_generation_service.generate_verification_pdf(
            tenant_id=current_user.tenant_id,
            user_id=current_user.user_id,
            verification_id=verification_id,
            practice_id=practice_id,
        )

        if result["success"]:
            logger.info(
                f"ENHANCED: PDF generated successfully for verification {verification_id}"
            )
            logger.info(
                f"ENHANCED: Advanced features used - {result['fields_replaced']} fields processed with compound element handling"
            )

            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "pdf_id": result["pdf_id"],
                        "history_id": result.get("history_id"),
                        "filename": result["filename"],
                        "fields_replaced": result["fields_replaced"],
                        "action": result.get("action", "generated"),
                        "enhanced_features": {
                            "compound_element_processing": True,
                            "smart_font_scaling": True,
                            "advanced_coordinate_mapping": True,
                            "suffix_based_field_mapping": True,
                        },
                    },
                }
            ), 200
        else:
            logger.error(f"ENHANCED: PDF generation failed: {result['error']}")
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 500

    except Exception as e:
        logger.error(f"Error in enhanced PDF generation: {str(e)}", exc_info=True)
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to generate enhanced PDF: {str(e)}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/pdf/download/<int:pdf_id>",
    methods=["GET"],
)
@token_required
def download_verification_pdf_enhanced(current_user, verification_id, pdf_id):
    """
    ENHANCED: Download a generated PDF with improved tracking
    Maintains all existing security while adding enhanced features
    """
    try:
        logger.info(
            f"=== ENHANCED PDF download requested for verification {verification_id}, pdf {pdf_id} by user: {current_user.username} ==="
        )

        # Keep existing security checks
        verification = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if not verification:
            logger.warning(f"Verification {verification_id} not found or access denied")
            return jsonify(
                {"success": False, "error": "Verification not found or access denied"}
            ), 404

        # Get PDF content
        pdf_info = pdf_generation_service.get_pdf_content(
            current_user.tenant_id, pdf_id
        )

        if not pdf_info:
            logger.warning(f"PDF {pdf_id} not found")
            return jsonify({"success": False, "error": "PDF not found"}), 404

        # Verify PDF belongs to this verification
        if pdf_info["verification_id"] != verification_id:
            logger.warning(
                f"PDF {pdf_id} does not belong to verification {verification_id}"
            )
            return jsonify(
                {"success": False, "error": "PDF does not belong to this verification"}
            ), 403

        # ENHANCED: Track the download with improved history
        try:
            download_result = pdf_generation_service.track_download(
                tenant_id=current_user.tenant_id,
                pdf_id=pdf_id,
                user_id=current_user.user_id,
            )
            if download_result["success"]:
                logger.info(
                    f"ENHANCED: Download tracked for PDF {pdf_id} with history update"
                )
            else:
                logger.warning(
                    f"ENHANCED: Download tracking partially failed: {download_result['message']}"
                )
        except Exception as download_error:
            logger.warning(f"Failed to track download: {str(download_error)}")
            # Continue with download even if tracking fails

        # Create response with PDF data
        from flask import Response

        response = Response(
            pdf_info["pdf_data"],
            mimetype="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{pdf_info["filename"]}"',
                "Content-Type": "application/pdf",
                "X-Enhanced-PDF": "true",  # Indicator that this was generated with enhanced features
                "X-PDF-ID": str(pdf_id),
                "X-Verification-ID": str(verification_id),
            },
        )

        logger.info(f"ENHANCED: PDF downloaded successfully: {pdf_info['filename']}")
        return response

    except Exception as e:
        logger.error(f"Error in enhanced PDF download: {str(e)}", exc_info=True)
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to download PDF: {str(e)}",
            }
        ), 500


@app.route("/api/eligibility-verifications/<int:verification_id>/pdfs", methods=["GET"])
@token_required
def get_verification_pdfs_enhanced(current_user, verification_id):
    """
    ENHANCED: Get list of generated PDFs for a verification with history information
    """
    try:
        logger.info(
            f"=== ENHANCED PDF list requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Keep existing security checks
        verification = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if not verification:
            return jsonify(
                {"success": False, "error": "Verification not found or access denied"}
            ), 404

        # ENHANCED: Get PDFs with history information
        pdfs = pdf_generation_service.get_generated_pdfs(
            tenant_id=current_user.tenant_id, verification_id=verification_id
        )

        # ENHANCED: Add metadata about advanced features used
        enhanced_pdfs = []
        for pdf in pdfs:
            enhanced_pdf = pdf.copy()
            enhanced_pdf["enhanced_features"] = {
                "has_history_tracking": pdf.get("history_id") is not None,
                "current_action": pdf.get("current_action", "unknown"),
                "fields_replaced": pdf.get("fields_replaced", 0),
                "generation_method": "enhanced_processing",
            }
            enhanced_pdfs.append(enhanced_pdf)

        logger.info(
            f"ENHANCED: Retrieved {len(enhanced_pdfs)} PDFs with history for verification {verification_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": enhanced_pdfs,
                "message": f"Retrieved {len(enhanced_pdfs)} enhanced PDFs for verification {verification_id}",
                "enhanced_features": {
                    "history_tracking": True,
                    "action_logging": True,
                    "regeneration_support": True,
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Error getting enhanced verification PDFs: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get PDFs: {str(e)}",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/pdfs/<int:pdf_id>/history",
    methods=["GET"],
)
@token_required
def get_pdf_history_enhanced(current_user, verification_id, pdf_id):
    """
    ENHANCED: Get complete history for a specific PDF with detailed tracking
    """
    try:
        logger.info(
            f"=== ENHANCED PDF history requested for PDF {pdf_id} by user: {current_user.username} ==="
        )

        # Keep existing security checks
        verification = eligibility_verification_service.get_verification_by_id(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if not verification:
            return jsonify(
                {"success": False, "error": "Verification not found or access denied"}
            ), 404

        # ENHANCED: Get comprehensive PDF history
        history = pdf_generation_service.get_pdf_history(
            tenant_id=current_user.tenant_id, pdf_id=pdf_id
        )

        # ENHANCED: Add analysis of history patterns
        history_analysis = {
            "total_actions": len(history),
            "action_types": list(set([h["action_type"] for h in history])),
            "regeneration_count": len(
                [h for h in history if h["action_type"] == "regenerated"]
            ),
            "download_count": len(
                [h for h in history if h["action_type"] == "downloaded"]
            ),
            "latest_action": history[0]["action_type"] if history else None,
            "creation_date": history[-1]["created_date"] if history else None,
        }

        logger.info(
            f"ENHANCED: Retrieved {len(history)} history records with analysis for PDF {pdf_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": {
                    "pdf_id": pdf_id,
                    "verification_id": verification_id,
                    "history": history,
                    "analysis": history_analysis,
                },
                "message": f"Retrieved {len(history)} history records for PDF {pdf_id}",
                "enhanced_features": {
                    "detailed_tracking": True,
                    "action_analysis": True,
                    "regeneration_tracking": True,
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Error getting enhanced PDF history: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to get PDF history: {str(e)}",
            }
        ), 500


# ENHANCED: New endpoint for PDF template validation
@app.route("/api/practices/<int:practice_id>/pdf-template/validate", methods=["GET"])
@token_required
def validate_pdf_template_enhanced(current_user, practice_id):
    """
    ENHANCED: Validate PDF template for a practice and show available field mappings
    """
    try:
        logger.info(
            f"=== ENHANCED PDF template validation requested for practice {practice_id} by user: {current_user.username} ==="
        )

        # Authorization check
        allowed_roles = ["admin", "Day Shift lead"]
        if current_user.user_role not in allowed_roles:
            logger.warning(
                f"Access denied for user {current_user.username}: role '{current_user.user_role}' not in {allowed_roles}"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Access denied.",
                }
            ), 403

        # Get template information
        template_info = pdf_generation_service.dao.get_template_for_practice(
            tenant_id=current_user.tenant_id, practice_id=practice_id
        )

        if not template_info:
            return jsonify(
                {
                    "success": False,
                    "error": "No template found",
                    "message": f"No PDF template found for practice {practice_id}",
                }
            ), 404

        # ENHANCED: Get sample field mappings to show what's possible
        sample_verification = (
            db.session.query(EligibilityVerification)
            .filter_by(tenantid=current_user.tenant_id, practiceid=practice_id)
            .first()
        )

        sample_fields = {}
        if sample_verification:
            sample_fields = pdf_generation_service.dao.get_verification_field_data(
                tenant_id=current_user.tenant_id,
                verification_id=sample_verification.verificationid,
                practice_id=practice_id,
            )

        # ENHANCED: Template analysis
        template_analysis = {
            "template_id": template_info["template_id"],
            "template_name": template_info["template_name"],
            "pdf_size_bytes": len(template_info["pdf_data"]),
            "pdf_size_mb": round(len(template_info["pdf_data"]) / (1024 * 1024), 2),
            "sample_field_mappings": sample_fields,
            "supported_features": {
                "compound_elements": True,
                "suffix_mapping": True,
                "smart_circling": True,
                "font_scaling": True,
                "coordinate_processing": True,
            },
        }

        logger.info(
            f"ENHANCED: Template validation completed for practice {practice_id}"
        )

        return jsonify(
            {
                "success": True,
                "data": template_analysis,
                "message": f"Template validation completed for practice {practice_id}",
                "enhanced_features": {
                    "field_mapping_preview": True,
                    "template_analysis": True,
                    "feature_detection": True,
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Error in enhanced template validation: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to validate template: {str(e)}",
            }
        ), 500


# ENHANCED: New endpoint for batch PDF generation
@app.route("/api/eligibility-verifications/pdf/generate-batch", methods=["POST"])
@token_required
def generate_batch_pdfs_enhanced(current_user):
    """
    ENHANCED: Generate PDFs for multiple verifications in batch with advanced processing
    """
    try:
        logger.info(
            f"=== ENHANCED Batch PDF generation requested by user: {current_user.username} ==="
        )

        data = request.get_json()
        verification_ids = data.get("verification_ids", [])
        practice_id = data.get("practice_id")

        if not verification_ids or not practice_id:
            return jsonify(
                {
                    "success": False,
                    "error": "verification_ids and practice_id are required",
                    "message": "Please provide verification_ids array and practice_id",
                }
            ), 400

        # Authorization check for batch operations
        if current_user.user_role not in ["admin", "Day Shift lead"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Access denied",
                    "message": "Batch PDF generation requires admin or Day Shift Executive privileges",
                }
            ), 403

        # ENHANCED: Process each verification with detailed tracking
        results = []
        successful_count = 0
        failed_count = 0

        for verification_id in verification_ids:
            try:
                # Check access for each verification
                verification = eligibility_verification_service.get_verification_by_id(
                    verification_id=verification_id,
                    tenant_id=current_user.tenant_id,
                    current_user=current_user,
                )

                if not verification:
                    results.append(
                        {
                            "verification_id": verification_id,
                            "success": False,
                            "error": "Access denied or not found",
                        }
                    )
                    failed_count += 1
                    continue

                # Generate PDF with enhanced processing
                result = pdf_generation_service.generate_verification_pdf(
                    tenant_id=current_user.tenant_id,
                    user_id=current_user.user_id,
                    verification_id=verification_id,
                    practice_id=practice_id,
                )

                if result["success"]:
                    results.append(
                        {
                            "verification_id": verification_id,
                            "success": True,
                            "pdf_id": result["pdf_id"],
                            "filename": result["filename"],
                            "fields_replaced": result["fields_replaced"],
                            "action": result.get("action", "generated"),
                        }
                    )
                    successful_count += 1
                else:
                    results.append(
                        {
                            "verification_id": verification_id,
                            "success": False,
                            "error": result["error"],
                        }
                    )
                    failed_count += 1

            except Exception as e:
                results.append(
                    {
                        "verification_id": verification_id,
                        "success": False,
                        "error": str(e),
                    }
                )
                failed_count += 1

        logger.info(
            f"ENHANCED: Batch PDF generation completed - {successful_count} successful, {failed_count} failed"
        )

        return jsonify(
            {
                "success": True,
                "data": {
                    "results": results,
                    "summary": {
                        "total_requested": len(verification_ids),
                        "successful": successful_count,
                        "failed": failed_count,
                        "success_rate": round(
                            (successful_count / len(verification_ids)) * 100, 2
                        ),
                    },
                },
                "message": f"Batch processing completed: {successful_count}/{len(verification_ids)} successful",
                "enhanced_features": {
                    "batch_processing": True,
                    "detailed_results": True,
                    "success_tracking": True,
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Error in enhanced batch PDF generation: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": f"Failed to generate batch PDFs: {str(e)}",
            }
        ), 500


@app.route("/api/practices/<int:practice_id>/patients", methods=["GET"])
@token_required
def get_practice_patients(current_user, practice_id):
    """
    Get all patients for a specific practice
    """
    try:
        logger.info(
            f"API: Fetching patients for practice {practice_id} by user {current_user.username}"
        )

        # Get query parameters
        search_term = request.args.get("search", "").strip()
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)

        # Call service
        result = patient_service.get_practice_patients(
            practice_id=practice_id,
            tenant_id=current_user.tenant_id,
            search_term=search_term if search_term else None,
            page=page,
            per_page=per_page,
        )

        logger.info(
            f"API: Successfully retrieved {len(result['patients'])} patients for practice {practice_id}"
        )

        return jsonify(
            {
                "success": True,
                "patients": result["patients"],
                "pagination": result["pagination"],
                "count": len(result["patients"]),
            }
        ), 200

    except ValueError as ve:
        logger.warning(f"API: Validation error in get_practice_patients: {str(ve)}")
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        logger.error(
            f"API: Error fetching patients for practice {practice_id}: {str(e)}"
        )
        return jsonify({"success": False, "error": "Failed to fetch patients"}), 500


@app.route("/api/patients/<int:patient_id>/eligibility-verifications", methods=["GET"])
@token_required
def get_patient_eligibility_verifications(current_user, patient_id):
    """
    Get eligibility verifications for a specific patient with role-based access control
    """
    try:
        logger.info(
            f"API: Fetching EV records for patient {patient_id} by user {current_user.username}"
        )

        # Get query parameters
        practice_id = request.args.get("practice_id", type=int)
        status = request.args.get("status", "all")
        search_term = request.args.get("search", "").strip()
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)

        # Call service with current_user for role-based filtering
        result = patient_service.get_patient_eligibility_verifications(
            patient_id=patient_id,
            tenant_id=current_user.tenant_id,
            practice_id=practice_id,
            status=status if status != "all" else None,
            search_term=search_term if search_term else None,
            page=page,
            per_page=per_page,
            current_user=current_user,  # IMPORTANT: Pass current_user for role-based access
        )

        logger.info(
            f"API: Successfully retrieved {len(result['verifications'])} EV records for patient {patient_id}"
        )

        return jsonify(
            {
                "success": True,
                "verifications": result["verifications"],
                "pagination": result["pagination"],
            }
        ), 200

    except ValueError as ve:
        logger.warning(
            f"API: Validation error in get_patient_eligibility_verifications: {str(ve)}"
        )
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        logger.error(
            f"API: Error fetching EV records for patient {patient_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": "Failed to fetch eligibility verifications"}
        ), 500


@app.route("/api/patients/<int:patient_id>/insurance-providers", methods=["GET"])
@token_required
def get_patient_insurance_providers(current_user, patient_id):
    """
    Get insurance providers for a specific patient
    """
    try:
        logger.info(
            f"API: Fetching insurance providers for patient {patient_id} by user {current_user.username}"
        )

        # Call service
        providers = patient_service.get_patient_insurance_providers(
            patient_id=patient_id, tenant_id=current_user.tenant_id
        )

        logger.info(
            f"API: Successfully retrieved {len(providers)} insurance providers for patient {patient_id}"
        )

        return jsonify(
            {"success": True, "providers": providers, "count": len(providers)}
        ), 200

    except ValueError as ve:
        logger.warning(
            f"API: Validation error in get_patient_insurance_providers: {str(ve)}"
        )
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        logger.error(
            f"API: Error fetching insurance providers for patient {patient_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": "Failed to fetch insurance providers"}
        ), 500


@app.route(
    "/api/patients/<int:patient_id>/inprogress-verification", methods=["POST"]
)  # Changed from GET to POST
@token_required
def check_patient_inprogress_verification(current_user, patient_id):
    """
    Check if patient has any InProgress verification for current user
    ENHANCED: Now accepts criteria in POST body (practice_id, insurance_provider_id)
    """
    try:
        # Get criteria from POST body instead of query parameters
        data = request.get_json() or {}
        practice_id = data.get("practice_id")
        insurance_provider_id = data.get("insurance_provider_id")

        logger.info(
            f"API: Checking InProgress EV for patient {patient_id} by user {current_user.username}"
        )
        logger.info(
            f"API: Criteria - practice_id: {practice_id}, insurance_provider_id: {insurance_provider_id}"
        )

        # Call enhanced service method with criteria
        result = patient_service.check_patient_inprogress_verification(
            patient_id=patient_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
            practice_id=practice_id,
            insurance_provider_id=insurance_provider_id,
        )

        logger.info(f"API: InProgress check result for patient {patient_id}: {result}")

        return jsonify({"success": True, "data": result}), 200

    except ValueError as ve:
        logger.warning(
            f"API: Validation error in check_patient_inprogress_verification: {str(ve)}"
        )
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        logger.error(
            f"API: Error checking InProgress EV for patient {patient_id}: {str(e)}"
        )
        return jsonify(
            {"success": False, "error": "Failed to check InProgress verification"}
        ), 500


@app.route(
    "/api/patients/<int:patient_id>/eligibility-verifications/<int:verification_id>/recreate",
    methods=["POST"],
)
@token_required
def recreate_patient_eligibility_verification(
    current_user, patient_id, verification_id
):
    """
    Recreate an eligibility verification record from an existing closed/completed verification
    Creates new EV with same patient and insurance data but fresh verification fields
    """
    try:
        # Get request data
        data = request.get_json() or {}
        practice_id = data.get("practice_id")
        insuranceproviderid = data.get("insurance_provider_id")
        logger.info(
            f"=== Recreate EV request for verification {verification_id}, patient {patient_id}, Insurance Provider ID {insuranceproviderid}, by user: {current_user.username} ==="
        )
        # Validate inputs
        if not patient_id or patient_id <= 0:
            logger.warning(f"Invalid patient ID: {patient_id}")
            return jsonify({"success": False, "error": "Invalid patient ID"}), 400

        # Validate inputs
        if not insuranceproviderid:
            logger.warning(f"Invalid insurance ID: {insuranceproviderid}")
            return jsonify({"success": False, "error": "Invalid patient ID"}), 400

        if not verification_id or verification_id <= 0:
            logger.warning(f"Invalid verification ID: {verification_id}")
            return jsonify({"success": False, "error": "Invalid verification ID"}), 400

        if not practice_id or practice_id <= 0:
            logger.warning(f"Invalid practice ID: {practice_id}")
            return jsonify({"success": False, "error": "Practice ID is required"}), 400

        logger.info(
            f"API: Recreating EV {verification_id} for patient {patient_id}, practice {practice_id}"
        )

        # Call service to recreate verification
        result = patient_service.recreate_patient_verification_record(
            patient_id=patient_id,
            original_verification_id=verification_id,
            practice_id=practice_id,
            insuranceproviderid=insuranceproviderid,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if not result:
            logger.warning(f"Failed to recreate verification {verification_id}")
            return jsonify(
                {
                    "success": False,
                    "error": "Failed to recreate eligibility verification",
                }
            ), 500

        logger.info(
            f"API: Successfully recreated EV - New verification ID: {result['new_verification_id']}"
        )

        # Add after successful recreation:
        try:
            activity_log_service.log_user_activity(
                user_id=current_user.user_id,
                user_name=current_user.username,
                action=f"EV recreated from {verification_id} -> {result['new_verification_id']}",
                status="SUCCESS",
                activity_type_id=50,  # EV004 - Recreated Eligibility Verification
                comments=f"Patient ID: {patient_id}, New EV: {result['new_ev_number']}",
            )
        except Exception as e:
            logger.error(f"Failed to log EV recreation: {str(e)}")

        return jsonify(
            {
                "success": True,
                "message": "Eligibility verification recreated successfully",
                "data": {
                    "original_verification_id": verification_id,
                    "new_verification_id": result["new_verification_id"],
                    "new_ev_number": result["new_ev_number"],
                    "patient_id": patient_id,
                    "practice_id": practice_id,
                    "status": "Open",
                    "created_by": current_user.username,
                },
            }
        ), 200

    except ValueError as ve:
        logger.warning(
            f"API: Validation error recreating EV {verification_id}: {str(ve)}"
        )
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        logger.error(
            f"API: Error recreating EV {verification_id} for patient {patient_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {"success": False, "error": "Failed to recreate eligibility verification"}
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/comments", methods=["GET"]
)
@token_required
def get_verification_comments(current_user, verification_id):
    """Get all comments for a verification using new comments table"""
    try:
        logger.info(
            f"Getting comments for verification {verification_id} by user: {current_user.username}"
        )

        # Optional field filter
        field_id = request.args.get("field_id")

        result = eligibility_verification_service.get_verification_comments(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            field_id=field_id,
            current_user=current_user,
        )

        if result["success"]:
            return jsonify(
                {
                    "success": True,
                    "data": {
                        "verification_id": verification_id,
                        "field_id": field_id,
                        "comments": result["comments"],
                        "total_comments": result["total_comments"],
                    },
                    "message": f"Retrieved {result['total_comments']} comments",
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error getting verification comments: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve comments",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/fields/<field_id>/comments",
    methods=["GET"],
)
@token_required
def get_field_comments(current_user, verification_id, field_id):
    """Get comments for a specific field using new comments table"""
    try:
        logger.info(
            f"Getting comments for field {field_id} in verification {verification_id}"
        )

        result = eligibility_verification_service.get_verification_comments(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            field_id=field_id,
            current_user=current_user,
        )

        if result["success"]:
            # Extract base field ID for response
            base_field_id = field_id
            if "_" in str(field_id) and not str(field_id).startswith("question"):
                base_field_id = int(field_id.split("_")[0])

            return jsonify(
                {
                    "success": True,
                    "data": {
                        "verification_id": verification_id,
                        "field_id": base_field_id,
                        "comments": result["comments"],
                        "total_comments": result["total_comments"],
                    },
                    "message": f"Retrieved {result['total_comments']} comments for field",
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error getting field comments: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve field comments",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/fields/<field_id>/comments",
    methods=["POST"],
)
@token_required
def add_field_comment(current_user, verification_id, field_id):
    """Add a comment to a specific field using new comments table"""
    try:
        logger.info(
            f"Adding comment to field {field_id} in verification {verification_id} by user: {current_user.username}"
        )

        data = request.get_json()
        if not data or "comment" not in data:
            logger.warning(f"No comment provided for field {field_id}")
            return jsonify(
                {
                    "success": False,
                    "error": "Comment is required",
                    "message": "Please provide a comment",
                }
            ), 400

        comment_text = data["comment"]
        comment_field = data.get("comment_field")

        logger.info(
            f"Received comment data: text='{comment_text}', field='{comment_field}'"
        )

        # Add comment through service
        result = eligibility_verification_service.add_field_comment(
            verification_id=verification_id,
            field_id=field_id,
            comment=comment_text,
            user_id=current_user.user_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
            comment_field=comment_field,
        )

        if result["success"]:
            logger.info(f"Comment added successfully for field {field_id}")
            # 18. COMMENT OPERATIONS - Add in comment routes
            # For add_field_comment:
            try:
                activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Comment added to EV {verification_id} field {field_id}",
                    status="SUCCESS",
                    activity_type_id=78,  # QC001 - QC comment added
                    comments=f"Comment ID: {result['comment_id']}",
                )
            except Exception as e:
                logger.error(f"Failed to log comment addition: {str(e)}")
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "comment_id": result["comment_id"],
                        "verification_id": verification_id,
                        "field_id": field_id,
                        "comment": comment_text,
                        "comment_field": comment_field,
                        "added_by": current_user.username,
                    },
                }
            ), 201
        else:
            logger.error(f"Failed to add comment: {result['error']}")
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error adding field comment: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to add comment",
            }
        ), 500


@app.route("/api/comments/<int:comment_id>", methods=["PUT"])
@token_required
def update_comment(current_user, comment_id):
    """Update an existing comment using new comments table"""
    try:
        logger.info(f"Updating comment {comment_id} by user: {current_user.username}")

        data = request.get_json()
        if not data or "comment" not in data:
            return jsonify(
                {
                    "success": False,
                    "error": "Comment is required",
                    "message": "Please provide a comment",
                }
            ), 400

        result = eligibility_verification_service.update_comment(
            comment_id=comment_id,
            new_comment=data["comment"],
            user_id=current_user.user_id,
            current_user=current_user,
        )

        if result["success"]:
            logger.info(f"Comment {comment_id} updated successfully")
            # For update_comment:
            try:
                activity_log_service.log_user_activity(
                    user_id=current_user.user_id,
                    user_name=current_user.username,
                    action=f"Comment {comment_id} updated",
                    status="SUCCESS",
                    activity_type_id=79,  # QC002 - QC comment updated
                    comments=f"Comment updated by {current_user.username}",
                )
            except Exception as e:
                logger.error(f"Failed to log comment update: {str(e)}")
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "comment_id": comment_id,
                        "updated_by": current_user.username,
                    },
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error updating comment: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to update comment",
            }
        ), 500


@app.route("/api/comments/<int:comment_id>", methods=["DELETE"])
@token_required
def delete_comment(current_user, comment_id):
    """Delete a comment using new comments table"""
    try:
        logger.info(f"Deleting comment {comment_id} by user: {current_user.username}")

        result = eligibility_verification_service.delete_comment(
            comment_id=comment_id,
            user_id=current_user.user_id,
            current_user=current_user,
        )

        if result["success"]:
            logger.info(f"Comment {comment_id} deleted successfully")
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "comment_id": comment_id,
                        "deleted_by": current_user.username,
                    },
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error deleting comment: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to delete comment",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/fields/<field_id>/comments/<int:comment_id>",
    methods=["PUT"],
)
@token_required
def update_field_comment(current_user, verification_id, field_id, comment_id):
    """Update an existing field comment using new comments table"""
    try:
        logger.info(f"Updating comment {comment_id} for field {field_id}")

        data = request.get_json()
        if not data or "comment" not in data:
            return jsonify(
                {
                    "success": False,
                    "error": "Comment is required",
                    "message": "Please provide a comment",
                }
            ), 400

        result = eligibility_verification_service.update_comment(
            comment_id=comment_id,
            new_comment=data["comment"],
            user_id=current_user.user_id,
            current_user=current_user,
        )

        if result["success"]:
            logger.info(f"Comment {comment_id} updated successfully")
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "comment_id": comment_id,
                        "updated_by": current_user.username,
                    },
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error updating comment: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to update comment",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/fields/<field_id>/comments/<int:comment_id>",
    methods=["DELETE"],
)
@token_required
def delete_field_comment(current_user, verification_id, field_id, comment_id):
    """Delete a field comment using new comments table"""
    try:
        logger.info(f"Deleting comment {comment_id} for field {field_id}")

        result = eligibility_verification_service.delete_comment(
            comment_id=comment_id,
            user_id=current_user.user_id,
            current_user=current_user,
        )

        if result["success"]:
            logger.info(f"Comment {comment_id} deleted successfully")
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "data": {
                        "comment_id": comment_id,
                        "deleted_by": current_user.username,
                    },
                }
            ), 200
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result["error"],
                    "message": result["message"],
                }
            ), 400

    except Exception as e:
        logger.error(f"Error deleting comment: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to delete comment",
            }
        ), 500


# Assignment history route (no previous DSE route since you removed it)
@app.route(
    "/api/eligibility-verifications/<int:verification_id>/assignment-history",
    methods=["GET"],
)
@token_required
def get_ev_assignment_history(current_user, verification_id):
    """Get assignment history for a specific verification record"""
    try:
        logger.info(
            f"=== Assignment history requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Use the service layer
        result = eligibility_verification_service.get_assignment_history(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        logger.info(
            f"Successfully retrieved {result['total_assignments']} assignment history entries"
        )

        return jsonify(
            {
                "success": True,
                "data": result,
                "message": f"Assignment history retrieved for verification {verification_id}",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error getting assignment history: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Invalid request parameters"}
        ), 400

    except Exception as e:
        logger.error(
            f"Error getting assignment history for verification {verification_id}: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to get assignment history",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/qc-reject", methods=["POST"]
)
@token_required
def qc_reject_ev_verification(current_user, verification_id):
    """QC Reject a verification and reassign to another user"""
    try:
        logger.info(
            f"=== QC Reject requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Check if user is QC
        if current_user.user_role != "Quality Control":
            logger.warning(
                f"Access denied for user {current_user.username}: not a QC user"
            )
            return jsonify(
                {
                    "success": False,
                    "error": "Access denied",
                    "message": "Only Quality Control users can reject records",
                }
            ), 403

        data = request.get_json()
        assigned_to_emp_id = data.get("assigned_to_emp_id")

        if not assigned_to_emp_id:
            logger.warning("No assigned_to_emp_id provided in QC reject request")
            return jsonify(
                {
                    "success": False,
                    "error": "Missing data",
                    "message": "Please provide assigned_to_emp_id",
                }
            ), 400

        logger.info(
            f"QC rejecting verification {verification_id} and reassigning to employee {assigned_to_emp_id}"
        )

        # Use the service layer
        result = eligibility_verification_service.qc_reject_and_reassign(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            assigned_to_emp_id=assigned_to_emp_id,
            current_user=current_user,
        )

        logger.info(
            f"QC reject and reassignment completed successfully: {result['message']}"
        )

        return jsonify(
            {"success": True, "data": result, "message": result["message"]}
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error in QC reject: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Validation error"}
        ), 403 if "Access denied" in str(e) else 400

    except Exception as e:
        logger.error(f"Error in QC reject for verification {verification_id}: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to QC reject and reassign verification",
            }
        ), 500


@app.route(
    "/api/eligibility-verifications/<int:verification_id>/mark-in-progress",
    methods=["POST"],
)
@token_required
def mark_ev_in_progress(current_user, verification_id):
    """Mark verification as In Progress when the newly assigned user opens it"""
    try:
        logger.info(
            f"=== Mark in progress requested for verification {verification_id} by user: {current_user.username} ==="
        )

        # Use the service layer
        result = eligibility_verification_service.mark_verification_in_progress(
            verification_id=verification_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
        )

        if result["status_updated"]:
            logger.info(f"Verification {verification_id} status updated to In Progress")
        else:
            logger.info(
                f"Verification {verification_id} status was already {result['new_status']}, no update needed"
            )

        return jsonify(
            {
                "success": True,
                "data": result,
                "message": "Verification status processed successfully",
            }
        ), 200

    except ValueError as e:
        logger.warning(f"Validation error marking verification in progress: {str(e)}")
        return jsonify(
            {"success": False, "error": str(e), "message": "Validation error"}
        ), 400

    except Exception as e:
        logger.error(
            f"Error marking verification {verification_id} in progress: {str(e)}"
        )
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to update verification status",
            }
        ), 500


# ====================================================================
# ADD TO app.py - New endpoint for dashboard recent activities
# ====================================================================


@app.route("/api/dashboard/recent-activities", methods=["POST"])
@token_required
def get_dashboard_recent_activities(current_user):
    """Get recent activities with pagination for admin dashboard"""
    try:
        logger.info(
            f"=== Recent activities requested by user: {current_user.username} ==="
        )

        # Authorization check (admin only)
        if current_user.user_role != "admin":
            logger.warning(
                f"Access denied for user {current_user.username}: not an admin"
            )
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        # Get request data
        data = request.get_json() or {}
        limit = data.get("limit", 10)  # Items per page
        offset = data.get("offset", 0)  # Starting position
        max_total = data.get("max_total", 500)  # Maximum total activities to consider

        logger.info(
            f"Fetching recent activities - limit: {limit}, offset: {offset}, max_total: {max_total}"
        )

        # Get current tenant_id
        tenant_id = current_user.tenant_id

        # Call the activity service to get recent activities with pagination
        result = activity_log_service.get_recent_activities_paginated(
            tenant_id=tenant_id, limit=limit, offset=offset, max_total=max_total
        )

        # Format activities for frontend
        formatted_activities = []
        for activity in result["activities"]:
            # Map activity types to icons
            icon_mapping = {
                "LOGIN": "login",
                "CREATE": "users",
                "UPDATE": "clipboard",
                "DELETE": "file",
                "UPLOAD": "upload",
                "ASSIGN": "clipboard",
                "STATUS_CHANGE": "file",
                "COMMENT": "check",
                "FORM_SAVE": "file",
            }

            # Map modules to better descriptions
            module_mapping = {
                "User": "User Management",
                "EligibilityVerification": "Eligibility Verification",
                "Employee": "Employee Management",
                "FileUpload": "File Processing",
                "Assignment": "Task Assignment",
            }

            activity_icon = icon_mapping.get(
                activity.get("activity_type_code", ""), "users"
            )
            module_display = module_mapping.get(
                activity.get("module", ""), activity.get("module", "System")
            )

            formatted_activity = {
                "id": activity["log_id"],
                "description": activity["action"],
                "user_name": activity["user_name"],
                "user_email": activity.get("user_email"),
                "timestamp": activity["timestamp"],  # Already formatted
                "timestamp_iso": activity["timestamp"],  # For sorting if needed
                "status": activity.get("status", "SUCCESS"),
                "activity_type": activity.get("activity_type_code", "GENERAL"),
                "activity_icon": activity_icon,
                "module": module_display,
            }
            formatted_activities.append(formatted_activity)

        # Calculate pagination info - FIXED
        total_count = result["total_count"]
        current_page = (offset // limit) + 1
        total_pages = max(
            1, (total_count + limit - 1) // limit
        )  # Ceiling division, minimum 1
        has_more = offset + limit < total_count

        pagination_info = {
            "total_count": total_count,
            "current_page": current_page,
            "total_pages": total_pages,
            "has_more": has_more,
            "limit": limit,
            "offset": offset,
            "max_total": max_total,
            "showing_from": offset + 1,
            "showing_to": min(offset + limit, total_count),
        }

        logger.info(
            f"Pagination calculated: page {current_page}/{total_pages}, showing {pagination_info['showing_from']}-{pagination_info['showing_to']} of {total_count}"
        )

        logger.info(
            f"Retrieved {len(formatted_activities)} activities - Page {current_page} of {total_pages}"
        )

        return jsonify(
            {
                "success": True,
                "data": formatted_activities,
                "pagination": pagination_info,
                "message": f"Retrieved {len(formatted_activities)} recent activities",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving recent activities: {str(e)}")
        import traceback

        logger.error(f"Stack trace: {traceback.format_exc()}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve recent activities",
            }
        ), 500


@app.route("/api/dashboard/activity-summary", methods=["POST"])
@token_required
def get_dashboard_activity_summary(current_user):
    """Get activity summary stats for admin dashboard"""
    try:
        logger.info(
            f"Dashboard activity summary requested by user: {current_user.username}"
        )

        # Authorization check - only admin can view dashboard summary
        if current_user.user_role != "admin":
            return jsonify(
                {"success": False, "error": "Access denied. Admin privileges required."}
            ), 403

        # Get activity summary using DAO
        summary = activity_log_service.activity_log_dao.get_dashboard_activity_summary(
            tenant_id=current_user.tenant_id
        )

        return jsonify(
            {
                "success": True,
                "data": summary,
                "message": "Activity summary retrieved successfully",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error retrieving dashboard activity summary: {str(e)}")
        return jsonify(
            {
                "success": False,
                "error": "Internal server error",
                "message": "Failed to retrieve activity summary",
            }
        ), 500


@app.route("/api/forgot-password", methods=["POST"])
def forgot_password():
    """
    Handle forgot password requests with activity logging
    """
    data = request.get_json()
    logger.info(f"Forgot password attempt for: {data.get('email', 'Unknown')}")

    try:
        # Validate required fields
        required_fields = ["email", "first_name", "last_name"]
        for field in required_fields:
            if not data.get(field):
                return jsonify(
                    {"success": False, "message": f'Field "{field}" is required'}
                ), 400

        # Process forgot password request with activity logging
        result = user_service.process_forgot_password(
            email=data["email"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            activity_log_service=activity_log_service,
        )

        logger.info(f"Forgot password successful for: {data['email']}")

        # Check if email sending failed
        if result.get("email_error"):
            return jsonify(
                {
                    "success": True,
                    "message": result["message"],
                    "email_failed": True,
                    "new_password": result.get(
                        "password_in_response"
                    ),  # Only for development
                }
            ), 200

        return jsonify({"success": True, "message": result["message"]}), 200

    except ValueError as e:
        logger.warning(
            f"Forgot password validation failed for {data.get('email', 'Unknown')}: {str(e)}"
        )
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        logger.error(
            f"Forgot password error for {data.get('email', 'Unknown')}: {str(e)}"
        )
        return jsonify(
            {
                "success": False,
                "message": "An error occurred while processing your request",
            }
        ), 500


@app.route("/api/change-password", methods=["POST"])
def change_password():
    """
    Handle change password requests with activity logging
    """
    data = request.get_json()
    logger.info(f"Change password attempt for: {data.get('email', 'Unknown')}")

    try:
        # Validate required fields
        required_fields = [
            "email",
            "current_password",
            "new_password",
            "confirm_password",
        ]
        for field in required_fields:
            if not data.get(field):
                return jsonify(
                    {"success": False, "message": f'Field "{field}" is required'}
                ), 400

        # Validate password confirmation
        if data["new_password"] != data["confirm_password"]:
            return jsonify(
                {
                    "success": False,
                    "message": "New password and confirm password do not match",
                }
            ), 400

        # Process change password request with activity logging
        result = user_service.change_password(
            email=data["email"],
            current_password=data["current_password"],
            new_password=data["new_password"],
            activity_log_service=activity_log_service,
        )

        logger.info(f"Change password successful for: {data['email']}")

        return jsonify({"success": True, "message": result["message"]}), 200

    except ValueError as e:
        logger.warning(
            f"Change password validation failed for {data.get('email', 'Unknown')}: {str(e)}"
        )
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        logger.error(
            f"Change password error for {data.get('email', 'Unknown')}: {str(e)}"
        )
        return jsonify(
            {
                "success": False,
                "message": "An error occurred while changing your password",
            }
        ), 500


@app.route("/api/verify-token", methods=["GET"])
@token_required
def verify_token(current_user):
    """Verify token and return user information"""
    try:
        logger.info(f"Token verification for user: {current_user.username}")

        return (
            jsonify(
                {
                    "valid": True,
                    "user_id": current_user.user_id,
                    "username": current_user.username,
                    "role_name": current_user.role.role_name,
                    "message": "Token is valid",
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Token verification error: {str(e)}")
        return jsonify({"valid": False, "message": "Token verification failed"}), 401


@app.route("/api/dashboard/stats", methods=["GET"])
@token_required
def get_dashboard_stats(current_user):
    """Get dashboard statistics"""
    try:
        logger.info(
            f"=== Dashboard stats requested by user: {current_user.username} ==="
        )

        # Get statistics from services
        stats = {
            "total_practices": 0,
            "insurance_providers": 0,
            "active_users": 0,
            "inactive_users": 0,
        }

        try:
            # Get practice count
            practices = practice_service.list_all_by_tenants(current_user.tenant_id)
            stats["total_practices"] = len(
                [p for p in practices if p.status == "Active"]
            )

            # Get insurance provider count
            providers = insurance_provider_service.list_all()
            stats["insurance_providers"] = len([p for p in providers if p.isactive])

            # Get user counts
            employees = employee_service.get_all_employees(current_user.tenant_id)
            stats["active_users"] = len(
                [e for e in employees if e.is_active and e.user.status == "active"]
            )
            stats["inactive_users"] = len(
                [e for e in employees if not e.is_active or e.user.status != "active"]
            )

        except Exception as stats_error:
            logger.warning(f"Error calculating some stats: {str(stats_error)}")
            # Continue with partial stats

        logger.info(f"Dashboard stats calculated: {stats}")

        return jsonify(
            {
                "success": True,
                "data": stats,
                "message": "Dashboard statistics retrieved successfully",
            }
        ), 200

    except Exception as e:
        logger.error(f"Error getting dashboard stats: {str(e)}")
        return jsonify(
            {"success": False, "message": "Failed to retrieve dashboard statistics"}
        ), 500


@app.route("/api/active-practices", methods=["GET"])
@app.route("/api/active-practices/<int:exclude_emp_id>", methods=["GET"])
@token_required
def get_active_practices_for_assignment(current_user, exclude_emp_id=None):
    """Get active practices for Day Shift lead assignment - Admin only"""
    logger.info(
        f"User {current_user.username} requesting active practices for assignment"
    )

    if current_user.user_role != "admin":
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        # Get all active practices
        all_practices = assignment_service.get_active_practices_for_assignment(
            current_user.tenant_id
        )

        if exclude_emp_id:
            # FIXED: For edit mode - show practices assigned to OTHER employees (exclude them)
            # but INCLUDE practices assigned to the current employee being edited
            from models.eligibility_verification_assignmentrules import (
                EligibilityVerificationAssignmentRules,
            )

            assigned_to_others = (
                db.session.query(EligibilityVerificationAssignmentRules.practiceid)
                .filter(
                    EligibilityVerificationAssignmentRules.tenantid
                    == current_user.tenant_id,
                    EligibilityVerificationAssignmentRules.isactive,
                    EligibilityVerificationAssignmentRules.assignedto
                    != exclude_emp_id,  # Only exclude practices assigned to OTHER employees
                )
                .all()
            )

            assigned_to_others_ids = [p[0] for p in assigned_to_others]

            # Show all practices EXCEPT those assigned to other employees
            available_practices = [
                p
                for p in all_practices["practices"]
                if p["practice_id"] not in assigned_to_others_ids
            ]
        else:
            # For new employee creation, show only unassigned practices
            from models.eligibility_verification_assignmentrules import (
                EligibilityVerificationAssignmentRules,
            )

            all_assigned_practices = (
                db.session.query(EligibilityVerificationAssignmentRules.practiceid)
                .filter(
                    EligibilityVerificationAssignmentRules.tenantid
                    == current_user.tenant_id,
                    EligibilityVerificationAssignmentRules.isactive,
                )
                .all()
            )

            all_assigned_practice_ids = [p[0] for p in all_assigned_practices]

            available_practices = [
                p
                for p in all_practices["practices"]
                if p["practice_id"] not in all_assigned_practice_ids
            ]

        return jsonify(
            {
                "success": True,
                "practices": available_practices,
                "total_practices": len(available_practices),
            }
        ), 200

    except Exception as e:
        logger.exception("Failed to retrieve active practices for assignment")
        return jsonify({"message": f"Failed to retrieve practices: {str(e)}"}), 500


@app.route("/api/employees/<int:emp_id>/practice-assignments", methods=["GET"])
@token_required
def get_employee_practice_assignments(current_user, emp_id):
    """Get practice assignments for an employee - Admin only"""
    logger.info(
        f"User {current_user.username} requesting practice assignments for employee {emp_id}"
    )

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        result = assignment_service.get_employee_practice_assignments(
            emp_id, current_user.tenant_id
        )

        logger.info(
            f"Retrieved {result['total_assignments']} practice assignments for employee {emp_id}"
        )

        return jsonify(
            {
                "success": True,
                "employee_id": emp_id,
                "assignments": result["assignments"],
                "total_assignments": result["total_assignments"],
            }
        ), 200

    except Exception as e:
        logger.exception(
            f"Failed to retrieve practice assignments for employee {emp_id}"
        )
        return jsonify(
            {"message": f"Failed to retrieve practice assignments: {str(e)}"}
        ), 500


# UTILITY ROUTES: Sequence management
@app.route("/api/admin/reset-assignment-sequence", methods=["POST"])
@token_required
def reset_assignment_sequence(current_user):
    """Manually reset assignment rule sequence - Admin only utility"""
    logger.info(f"User {current_user.username} requesting manual sequence reset")

    if current_user.user_role != "admin":
        logger.info(f"Access denied for user {current_user.username}. Not an admin.")
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        # Get current state
        from models.eligibility_verification_assignmentrules import (
            EligibilityVerificationAssignmentRules,
        )
        from sqlalchemy import text

        # Get max ruleid
        max_rule_id = (
            db.session.query(
                db.func.max(EligibilityVerificationAssignmentRules.ruleid)
            ).scalar()
            or 0
        )

        # Get current sequence value
        try:
            current_seq_result = db.session.execute(
                text(
                    "SELECT currval('eligibility_verification_assignmentrules_ruleid_seq')"
                )
            ).fetchone()
            current_seq = current_seq_result[0] if current_seq_result else 0
        except Exception as seq_error:
            logger.warning(f"Could not get current sequence value: {str(seq_error)}")
            current_seq = 0

        # Reset sequence
        new_seq_val = max_rule_id + 1
        db.session.execute(
            text(
                f"ALTER SEQUENCE eligibility_verification_assignmentrules_ruleid_seq RESTART WITH {new_seq_val}"
            )
        )
        db.session.commit()

        logger.info(f"Manual sequence reset completed: {current_seq} -> {new_seq_val}")

        return jsonify(
            {
                "success": True,
                "message": "Assignment rule sequence reset successfully",
                "details": {
                    "max_existing_ruleid": max_rule_id,
                    "old_sequence_value": current_seq,
                    "new_sequence_value": new_seq_val,
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Failed to reset assignment sequence: {str(e)}")
        try:
            db.session.rollback()
        except Exception:
            pass
        return jsonify(
            {"success": False, "message": f"Failed to reset sequence: {str(e)}"}
        ), 500


@app.route("/api/admin/check-assignment-sequence", methods=["GET"])
@token_required
def check_assignment_sequence_status(current_user):
    """Check assignment rule sequence status - Admin only"""
    logger.info(f"User {current_user.username} checking sequence status")

    if current_user.user_role != "admin":
        return jsonify({"message": "Access denied. Admin privileges required."}), 403

    try:
        from models.eligibility_verification_assignmentrules import (
            EligibilityVerificationAssignmentRules,
        )
        from sqlalchemy import text

        # Get max ruleid
        max_rule_id = (
            db.session.query(
                db.func.max(EligibilityVerificationAssignmentRules.ruleid)
            ).scalar()
            or 0
        )

        # Get current sequence value
        try:
            current_seq_result = db.session.execute(
                text(
                    "SELECT currval('eligibility_verification_assignmentrules_ruleid_seq')"
                )
            ).fetchone()
            current_seq = current_seq_result[0] if current_seq_result else 0
        except Exception as seq_error:
            current_seq = "Error: " + str(seq_error)

        # Get total count
        total_rules = db.session.query(EligibilityVerificationAssignmentRules).count()

        # Check for issues
        sequence_ok = isinstance(current_seq, int) and current_seq > max_rule_id

        return jsonify(
            {
                "success": True,
                "sequence_status": {
                    "max_existing_ruleid": max_rule_id,
                    "current_sequence_value": current_seq,
                    "total_rules_count": total_rules,
                    "sequence_is_ok": sequence_ok,
                    "next_available_id": current_seq + 1
                    if isinstance(current_seq, int)
                    else "Unknown",
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"Failed to check sequence status: {str(e)}")
        return jsonify(
            {"success": False, "message": f"Failed to check sequence: {str(e)}"}
        ), 500


# if __name__ == '__main__':
#     logger.info("Creating database tables...")
#     scheduler_initialized = False
#     with app.app_context():
#         db.create_all()
#         print("os.environ.get('WERKZEUG_RUN_MAIN')", os.environ.get('WERKZEUG_RUN_MAIN'))
#         print("app.debug", app.debug)
#         initialize_pdf_scheduler()
#     app.run(debug=True)
if __name__ == "__main__":
    # This block runs when you execute the file directly (development)
    app.logger.info("Creating database tables...")
    with app.app_context():
        db.create_all()
        initialize_pdf_scheduler(app)
        # Add any other initialization functions here

    app.run(debug=True)
else:
    # This block runs when the file is imported by Gunicorn (production)
    app.logger.info("Application imported by WSGI server - initializing...")
    with app.app_context():
        db.create_all()
        initialize_pdf_scheduler(app)
        # Add any other initialization functions here
