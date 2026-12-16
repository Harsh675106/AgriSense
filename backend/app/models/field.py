from sqlalchemy import Column, Date, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from geoalchemy2 import Geometry, WKTElement
from app.core.database import Base


class UniversalGeometry(TypeDecorator):
    """
    Geometry type that uses PostGIS Geometry when using PostgreSQL,
    and Text (storing WKT) when using SQLite or other databases.
    """
    impl = Text
    cache_ok = True

    def __init__(self, geometry_type="GEOMETRY", srid=4326, spatial_index=False, **kwargs):
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid
        self.spatial_index = spatial_index
        self.postgis_geom = Geometry(geometry_type=geometry_type, srid=srid, spatial_index=spatial_index, **kwargs)

    def load_dialect_impl(self, dialect):
        if dialect is None:
            return Text()
        if dialect.name == "postgresql":
            return dialect.type_descriptor(self.postgis_geom)
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value
        if isinstance(value, WKTElement):
            return str(value.data)
        return str(value)

    def process_result_value(self, value, dialect):
        return value


class Field(Base):
    __tablename__ = "fields"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    analyses = relationship("AnalysisResult", back_populates="field", cascade="all, delete-orphan")
    
    # PostGIS / SQLite Spatial Fields
    geometry = Column(UniversalGeometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=False)
    centroid = Column(UniversalGeometry(geometry_type="POINT", srid=4326), nullable=False)
    
    # Area and Perimeter Measurements
    area_m2 = Column(Float, nullable=False)
    area_hectares = Column(Float, nullable=False)
    area_acres = Column(Float, nullable=False)
    perimeter_m = Column(Float, nullable=False)
    
    # Centroid coordinate extraction for convenience
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    
    # Location Metadata (Reverse Geocoded)
    village = Column(String, nullable=True)
    district = Column(String, nullable=True)
    state = Column(String, nullable=True)
    country = Column(String, nullable=True)
    postal_code = Column(String, nullable=True)
    
    # Farm details entered by the farmer (all optional). They override satellite estimates.
    confirmed_crop = Column(String, nullable=True)
    sowing_date = Column(Date, nullable=True)
    irrigation_method = Column(String, nullable=True)      # flood | sprinkler | drip
    last_irrigation_date = Column(Date, nullable=True)
    farm_info_updated_at = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", backref="fields")
