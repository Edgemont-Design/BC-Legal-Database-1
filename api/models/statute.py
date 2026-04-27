from sqlalchemy import BigInteger, Column, Date, ForeignKey, String, Text, TIMESTAMP, func
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from database import Base


class Statute(Base):
    __tablename__ = "statutes"

    id              = Column(BigInteger, primary_key=True)
    jurisdiction    = Column(String(20), nullable=False)
    statute_type    = Column(String(20), nullable=False)
    short_title     = Column(Text, nullable=False)
    long_title      = Column(Text)
    chapter         = Column(String(50))
    current_to_date = Column(Date)
    url_official    = Column(Text)
    full_text       = Column(Text)
    indexed_at      = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at      = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())

    chunks = relationship("StatuteChunk", back_populates="statute", cascade="all, delete-orphan")


class StatuteChunk(Base):
    __tablename__ = "statute_chunks"

    id          = Column(BigInteger, primary_key=True)
    statute_id  = Column(BigInteger, ForeignKey("statutes.id", ondelete="CASCADE"), nullable=False)
    section_ref = Column(String(100))
    chunk_text  = Column(Text, nullable=False)
    embedding   = Column(Vector(1536))
    created_at  = Column(TIMESTAMP(timezone=True), server_default=func.now())

    statute = relationship("Statute", back_populates="chunks")
