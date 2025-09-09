from datetime import datetime, timezone

# Import db from user model
from models.user import db

class Benefit(db.Model):
    __tablename__ = 'benefit'

    benefitnum = db.Column(db.Integer, primary_key=True)
    plannum = db.Column(db.Integer, db.ForeignKey('insplan.plannum'))
    benefittype = db.Column(db.String(50))
    coveragelevel = db.Column(db.String(100))
    monetaryamt = db.Column(db.Numeric(10, 2))
    coveragepercent = db.Column(db.Numeric(5, 2))
    quantity = db.Column(db.String(50))
    timeperiod = db.Column(db.String(50))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
