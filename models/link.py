from datetime import datetime, timezone

# Import db from user model
from models.user import db

class Link(db.Model):
    __tablename__ = 'links'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    link = db.Column(db.String(500), nullable=False)
    code = db.Column(db.String(255), unique=True, nullable=False)
    valid_until = db.Column(db.DateTime(timezone=True), nullable=False)
    status = db.Column(db.String(50), nullable=False, default='OPEN')
    is_one_time_use = db.Column(db.Boolean, default=True)
    reason_code = db.Column(
        db.Enum(
            "MAGIC_LINK",
            "EMPLOYEE_DECLARATION",
            name="link_reason_enum",
        ),
        nullable=False,
    )
    created_date = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    created_by = db.Column(db.Integer, nullable=True)
    last_modified_date = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    last_modified_by = db.Column(db.Integer, nullable=True)

    # Use string reference instead of direct class reference
    user = db.relationship('User', backref='links', lazy=True)