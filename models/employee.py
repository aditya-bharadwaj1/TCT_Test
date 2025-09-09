from datetime import datetime, timezone

# Import db from user model
from models import db


class Employee(db.Model):
    __tablename__ = 'employees'

    emp_id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    username = db.Column(db.String(50), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    date_created = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    date_updated = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc),
                             onupdate=datetime.now(timezone.utc))
    role_id = db.Column(db.Integer, db.ForeignKey('role.role_id'))
    role = db.relationship('Role', foreign_keys=[role_id])  
    role_name = db.Column(db.String(255))  # ✅ Just a cached string value, no FK

    # Use string reference instead of direct class reference
    user = db.relationship('User', backref='employee', lazy=True)
    # Add these lines after role_id and before the relationships:
    country_code = db.Column(db.String(5), default='+91', nullable=True)
    phone_num = db.Column(db.String(15), nullable=True)