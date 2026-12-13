ROUTING_CONFIG = {
    "general-chat": {
        "primary": {
            "provider": "mock",
            "model": "mock-model"
        },
        "fallbacks": [
            {
                "provider": "openai",
                "model": "gpt-4o-mini"
            },
            {
                "provider": "anthropic",
                "model": "configured-claude-model"
            },
            {
                "provider": "ollama",
                "model": "llama3.2"
            }
        ]
    },

    "local-chat": {
        "primary": {
            "provider": "ollama",
            "model": "llama3.2"
        },
        "fallbacks": [
            {
                "provider": "mock",
                "model": "mock-model"
            }
        ]
    }

}