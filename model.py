from sqlalchemy import Column , Integer , String , Text , ForeignKey
from db  import Base , engine

class User (Base):
    __tablename__ = "users"

    id = Column(Integer , primary_key=True)
    email = Column(String(100), unique=True)
    password = Column(String(100))

class Report(Base):
    __tablename__= "reports"

    id = Column(Integer , primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    resume_text = Column(Text)
    results = Column(Text)

from db import engine

print(Base.metadata.tables.keys())

Base.metadata.create_all(bind=engine)

print("Tables created successfully!")

