from sqlalchemy import BigInteger, Column, Date, ForeignKey, Integer, String, Text, TIMESTAMP, ARRAY, func
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from database import Base


class Jurisdiction(Base):
    __tablename__ = "jurisdictions"

    id    = Column(Integer, primary_key=True)
    code  = Column(String(10), nullable=False, unique=True)
    name  = Column(String(255), nullable=False)
    level = Column(String(50), nullable=False)


class Decision(Base):
    __tablename__ = "decisions"

    id                  = Column(BigInteger, primary_key=True)
    canlii_id           = Column(String(100), unique=True)
    jurisdiction_id     = Column(Integer, ForeignKey("jurisdictions.id"), nullable=False)
    citation            = Column(String(500), nullable=False)
    style_of_cause      = Column(Text, nullable=False)
    decision_date       = Column(Date)
    docket_number       = Column(String(100))
    language            = Column(String(5), default="en")
    url_canlii          = Column(Text)
    url_official        = Column(Text)
    full_text           = Column(Text)
    summary             = Column(Text)
    keywords            = Column(ARRAY(Text))
    statutes_considered = Column(ARRAY(Text))
    cases_cited         = Column(ARRAY(Text))
    judges              = Column(ARRAY(Text))
    decision_outcome    = Column(String(100))
    indexed_at          = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at          = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())

    jurisdiction = relationship("Jurisdiction")
    chunks       = relationship("DecisionChunk", back_populates="decision", cascade="all, delete-orphan")


class DecisionChunk(Base):
    __tablename__ = "decision_chunks"

    id          = Column(BigInteger, primary_key=True)
    decision_id = Column(BigInteger, ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    chunk_text  = Column(Text, nullable=False)
    embedding   = Column(Vector(1536))
    created_at  = Column(TIMESTAMP(timezone=True), server_default=func.now())

    decision = relationship("Decision", back_populates="chunks")
