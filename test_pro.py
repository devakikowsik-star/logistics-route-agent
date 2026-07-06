import os
from google import genai
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")
print(f"API Key starting with: {api_key[:10] if api_key else 'None'}")

models = ["gemini-2.5-pro", "gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"]

for model in models:
    print(f"\n--- Testing {model} ---")
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents="Say 'OK' if you receive this message.",
        )
        print(f"Result for {model}: SUCCESS! Response: {response.text.strip()}")
    except Exception as e:
        print(f"Result for {model}: FAILED! Error: {e}")
