from datetime import datetime, timezone
from models import db


class User(db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50))
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    created_date = db.Column(
        db.DateTime(timezone=True), default=datetime.now(timezone.utc)
    )
    last_modified_date = db.Column(
        db.DateTime(timezone=True),
        default=datetime.now(timezone.utc),
        onupdate=datetime.now(timezone.utc),
    )

    role_id = db.Column(db.Integer, db.ForeignKey("role.role_id"))

    role = db.relationship("Role", foreign_keys=[role_id])  # ✅ avoids ambiguity
    tenant_id = db.Column(db.Integer, nullable=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(50), nullable=False)

    last_login = db.Column(db.DateTime(timezone=True), nullable=True)
    created_by = db.Column(db.Integer, nullable=True)
    last_modified_by = db.Column(db.Integer, nullable=True)

    declaration_token = db.Column(db.String(255), unique=True, nullable=True)
    is_declared = db.Column(db.Boolean, default=False)

    magic_link = db.Column(db.String(255), unique=True, nullable=True)
    magic_link_status = db.Column(db.String(50), nullable=True)
    magic_link_created_date = db.Column(db.DateTime(timezone=True), nullable=True)
    magic_link_expiry_date = db.Column(db.DateTime(timezone=True), nullable=True)

    @property
    def user_role(self):
        return self.role.role_name if self.role else None
