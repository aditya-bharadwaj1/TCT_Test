from datetime import datetime, timezone
from models import db


class ActivityLog(db.Model):
    """
    Represents the activity_log table in the database.
    """

    __tablename__ = "activity_log"

    # Column definitions matching the image schema
    log_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    user_name = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    fileuploadid = db.Column(
        db.Integer, db.ForeignKey("fileupload.fileuploadid"), nullable=True
    )
    file_name = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(512), nullable=True)
    status = db.Column(db.String(20), nullable=True)

    # For timestamp columns, DateTime(timezone=True) corresponds to
    # 'timestamp with time zone' in PostgreSQL.
    processing_time = db.Column(db.DateTime(timezone=True), nullable=True)

    # The 'timestamp' column has a server-side default to set the current time
    # automatically upon record creation, similar to CURRENT_TIMESTAMP.
    timestamp = db.Column(
        db.DateTime(timezone=True), default=datetime.now(timezone.utc)
    )

    activity_type_id = db.Column(
        db.Integer, db.ForeignKey("activity_log_master.id"), nullable=True
    )
    comments = db.Column(db.String(500), nullable=True)

    # Relationships
    user = db.relationship("User", backref="activity_logs")
    file_upload = db.relationship("FileUpload", backref="activity_logs")
    activity_type = db.relationship("ActivityLogMaster", backref="activity_logs")