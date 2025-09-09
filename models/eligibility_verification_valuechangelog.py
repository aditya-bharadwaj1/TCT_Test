from datetime import datetime, timezone
from models.user import db


class EligibilityVerificationValueChangelog(db.Model):
    __tablename__ = 'eligibility_verification_valuechangelog'

    trackerid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'), nullable=False)
    verificationvalueid = db.Column(db.Integer, db.ForeignKey('eligibility_verification_values.verificationvalueid'), nullable=True)
    fieldid = db.Column(db.Integer, db.ForeignKey('practice_verification_field.practicefieldid'), nullable=False)
    oldvalue = db.Column(db.Text)
    newvalue = db.Column(db.Text)
    changedby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    changedate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), nullable=False)
    ev_question_response_id = db.Column(db.Integer, db.ForeignKey('eligibility_verification_questions_response.responseid'))
    # Maintenance fields
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), nullable=False)
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc), nullable=False)
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    

    def __repr__(self):
        return f'<EligibilityVerificationValueChangelog {self.trackerid}: Field {self.fieldid}, Changed by {self.changedby}>'