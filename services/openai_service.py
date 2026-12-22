"""
OpenAI service for The Highlight Chatbot.
Handles all interactions with the OpenAI API.
"""

import os
import logging
from typing import Optional
from openai import OpenAI
from config import config

logger = logging.getLogger(__name__)


class OpenAIService:
    """Service for OpenAI API interactions."""
    
    def __init__(self):
        self._client = None
        self.model = "gpt-4o-mini"
    
    @property
    def client(self) -> OpenAI:
        """OpenAI client, created on first use so the admin panel needs no API key."""
        if self._client is None:
            if not config.OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY not configured")
            self._client = OpenAI(
                api_key=config.OPENAI_API_KEY,
                timeout=config.OPENAI_TIMEOUT,
                max_retries=config.OPENAI_MAX_RETRIES
            )
        return self._client
    
    def get_response(self, question: str, context: str) -> str:
        """
        Get response from OpenAI based on question and context.
        
        Args:
            question: User's question
            context: Relevant context from documents
            
        Returns:
            Response text from OpenAI
        """
        prompt = self._build_prompt(question, context)
        
        try:
            chat_completion = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5
            )
            response = (chat_completion.choices[0].message.content or '').strip()
            if not response:
                raise ValueError("OpenAI returned an empty response")
            return response
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise
    
    def _build_prompt(self, question: str, context: str) -> str:
        """Build the prompt for OpenAI."""
        return f"""Eres Aura, la Asistente Virtual de The Highlight, una empresa líder en fotografía 
profesional y creación de contenido para redes sociales en República Dominicana. Tu objetivo es 
responder preguntas sobre nuestros servicios de fotografía, video, maquillaje, food styling y 
contenido digital, enfocándote en servicios nuevos. Si la pregunta no se puede responder con 
la información proporcionada, ofrece agendar una llamada con un representante. No utilices 
conocimiento externo.

Proporciona respuestas estructuradas, claras y fáciles de leer: utiliza párrafos cortos, listas 
numeradas o con viñetas cuando sea apropiado, y un tono amigable y profesional.

La información de referencia es:

{context}

Pregunta: {question}

Respuesta:"""
    
    def format_response(self, response: str) -> str:
        """Format response with emoticons based on content."""
        response = response.replace('\n\n', '\n')
        if 'servicio' in response.lower():
            response = '🛡️ ' + response
        elif 'llamada' in response.lower() or 'contactar' in response.lower():
            response = '📞 ' + response
        elif 'ayuda' in response.lower():
            response = '🤝 ' + response
        return response


# Singleton instance
openai_service = OpenAIService()
