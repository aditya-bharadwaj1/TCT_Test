from models import db
from datetime import datetime, timezone

class Role(db.Model):
    __tablename__ = 'role'

    role_id = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'), nullable=False)
    role_name = db.Column(db.String(255), nullable=False, unique=True)
    role_description = db.Column(db.String(255), nullable=False)
    role_name_display = db.Column(db.String(255), nullable=False)
    isactive = db.Column(db.Boolean, default=True)

    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=True)
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=True)
