import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL")

print("KEY:", api_key[:12])
print("MODEL:", model)

client = genai.Client(api_key=api_key)

response = client.models.generate_content(
    model=model,
    contents="Decí solamente: hola",
)

print(response.text)