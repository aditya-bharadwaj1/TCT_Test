from datetime import datetime, timezone
from models import db

class EligibilityVerificationQuestionResponse(db.Model):
    __tablename__ = 'eligibility_verification_questions_response'

    responseid = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))
    questionid = db.Column(db.Integer, db.ForeignKey('practice_verification_field_questions.questionid'))
    verificationid = db.Column(db.Integer, db.ForeignKey('eligibility_verification.verificationid'))
    responsetext = db.Column(db.String(255))
    questiontext = db.Column(db.String(255))
    adacodeid = db.Column(db.Integer, db.ForeignKey('ada_code_master.adacodeid'))
    code = db.Column(db.String(5))
    isactive = db.Column(db.Boolean, default=True)
    responsedate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    source = db.Column(db.String(50))
    # Relationships
    tenant = db.relationship('Tenant', backref='eligibility_verification_responses')
    question = db.relationship('PracticeVerificationFieldQuestion', backref='responses')
    verification = db.relationship('EligibilityVerification', backref='question_responses')
    ada_code = db.relationship('AdaCodeMaster', backref='verification_responses')
    created_by_user = db.relationship('User', foreign_keys=[createdby], backref='created_eligibility_responses')
    modified_by_user = db.relationship('User', foreign_keys=[lastmodifiedby], backref='modified_eligibility_responses')