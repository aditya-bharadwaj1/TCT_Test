from datetime import datetime, timezone

# Import db from user model
from models.user import db


class PracticeVerificationField(db.Model):
    __tablename__ = 'practice_verification_field'

    practicefieldid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenant.tenantid'))
    fieldid = db.Column(db.Integer, db.ForeignKey('verification_field.fieldid'))
    practiceid = db.Column(db.Integer, db.ForeignKey('practice.practiceid'))
    plannum = db.Column(db.Integer, db.ForeignKey('insplan.plannum'))
    pdftemplatefile = db.Column(db.LargeBinary)
    pdffieldlabel = db.Column(db.String(50))
    isactive = db.Column(db.Boolean, default=True)
    source = db.Column(db.String(50), default='online')
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    section = db.Column(db.String(50))
    adacodeid = db.Column(db.Integer, db.ForeignKey('ada_code_master.adacodeid'))  # Assuming FK; adjust if needed
    field_type = db.Column(db.String(50))
    code = db.Column(db.String(5))
    practice_field_description = db.Column(db.String(50))
    replace_type = db.Column(db.String(50))