import os
from dotenv import load_dotenv
load_dotenv()

from dependency_injector import containers, providers

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.embedding.encoders import EncoderToolkit
from app.application.services.vector_search_service import VectorSearchService
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.similar_search_service import SimilarSearchService
from app.application.services.hybrid_search_service import HybridSearchService
from app.application.services.reranking_service import RerankingService
from app.application.services.qa_answering_service import QAAnsweringService
from app.application.services.trake_alignment_service import TRAKEAlignmentService


class Container(containers.DeclarativeContainer):
    """Dependency Injection Container quản lý khởi tạo các Repositories và Services."""
    wiring_config = containers.WiringConfiguration(modules=["app.handler.router"])

    qdrant_url = providers.Object(os.getenv("QDRANT_URL", "http://localhost:6333"))
    qdrant_api_key = providers.Object(os.getenv("QDRANT_API_KEY", None))
    mongodb_uri = providers.Object(os.getenv("MONGODB_URI", "mongodb://localhost:27017"))

    qdrant_store = providers.Singleton(QdrantVectorStore, url=qdrant_url, api_key=qdrant_api_key)
    mongo_repo = providers.Singleton(MongoMetadataRepository, uri=mongodb_uri)

    query_encoding = providers.Singleton(EncoderToolkit)

    vector_search_service = providers.Singleton(
        VectorSearchService, qdrant_store=qdrant_store, query_encoding=query_encoding
    )
    ocr_search_service = providers.Singleton(OCRSearchService, mongo_repo=mongo_repo)
    asr_search_service = providers.Singleton(ASRSearchService, mongo_repo=mongo_repo)
    similar_search_service = providers.Singleton(SimilarSearchService, qdrant_store=qdrant_store, mongo_repo=mongo_repo)
    hybrid_search_service = providers.Singleton(
        HybridSearchService,
        mongo_repo=mongo_repo,
        qdrant_store=qdrant_store,
        vector_service=vector_search_service,
    )
    reranking_service = providers.Singleton(RerankingService)
    qa_answering_service = providers.Singleton(
        QAAnsweringService,
        mongo_repo=mongo_repo,
        qdrant_store=qdrant_store,
        ocr_service=ocr_search_service,
        asr_service=asr_search_service,
        hybrid_service=hybrid_search_service,
    )
    trake_alignment_service = providers.Singleton(
        TRAKEAlignmentService,
        qdrant_store=qdrant_store,
        mongo_repo=mongo_repo,
        query_encoding=query_encoding,
    )
