from datetime import datetime, timezone
from models import db

class PracticeVerificationFieldQuestion(db.Model):
    __tablename__ = 'practice_verification_field_questions'

    questionid = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))
    practicefieldid = db.Column(db.Integer, db.ForeignKey('practice_verification_field.practicefieldid'))
    questionlabel = db.Column(db.String(50))
    questiontext = db.Column(db.String(255))
    isactive = db.Column(db.Boolean, default=True)
    ismandatory = db.Column(db.Boolean, default=False)
    responsetype = db.Column(db.String(50), default='Text')
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))

    # Relationships
    tenant = db.relationship('Tenant', backref='practice_verification_questions')
    practice_field = db.relationship('PracticeVerificationField', backref='questions')
    created_by_user = db.relationship('User', foreign_keys=[createdby], backref='created_practice_questions')
    modified_by_user = db.relationship('User', foreign_keys=[lastmodifiedby], backref='modified_practice_questions')
