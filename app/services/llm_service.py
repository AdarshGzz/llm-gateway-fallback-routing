from app.models.schemas import ChatRequest, ChatResponse
from app.services.provider_router import ProviderRouter


class LLMService:

    def __init__(self, router: ProviderRouter):
        self.router = router

    async def generate(self, request: ChatRequest) -> ChatResponse:

        provider, actual_model = self.router.resolve(request.model)

        provider_request = request.model_copy(
            update={"model": actual_model}
        )

        response = await provider.generate(provider_request)

        return response