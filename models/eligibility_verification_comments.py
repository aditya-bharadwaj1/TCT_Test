
from datetime import datetime, timezone
from models.user import db

class EligibilityVerificationComments(db.Model):
    __tablename__ = 'eligibility_verification_comments'
    
    comment_id = db.Column(db.Integer, primary_key=True)
    eligibility_verification_value_id = db.Column(db.Integer, db.ForeignKey('eligibility_verification_values.verificationvalueid'), nullable=True)
    question_response_id = db.Column(db.Integer, db.ForeignKey('eligibility_verification_questions_response.responseid'), nullable=True)
    comments = db.Column(db.Text, nullable=False)
    comment_field_name = db.Column(db.String(100), nullable=True)
    tenant_id = db.Column(db.Integer, nullable=False)
    
    # Maintenance fields
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), nullable=False)
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc), nullable=False)
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'), nullable=False)
    
    def __repr__(self):
        return f'<EligibilityVerificationComments {self.comment_id}: {self.comments[:50]}...>'