from datetime import datetime, timezone
from models import db  # Ensure `db` is your SQLAlchemy instance
class ActivityLogMaster(db.Model):
    __tablename__ = 'activity_log_master'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    module = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    is_active = db.Column(db.Boolean, default=True)