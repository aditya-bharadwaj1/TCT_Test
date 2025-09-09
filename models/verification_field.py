from datetime import datetime, timezone

# Import db from user model
from models.user import db

class VerificationField(db.Model):
    __tablename__ = 'verification_field'

    fieldid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenant.tenantid'))
    fieldname = db.Column(db.String(100))
    fieldsection = db.Column(db.String(100))
    datatype = db.Column(db.String(50))
    fielddescription = db.Column(db.String(255))
    displayorder = db.Column(db.Integer)
    issystemdefault = db.Column(db.Boolean, default=False)
    isactive = db.Column(db.Boolean, default=True)
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    field_type = db.Column(db.String(50), nullable=False)