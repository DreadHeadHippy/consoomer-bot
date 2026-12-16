FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY consoomer_bot ./consoomer_bot
CMD ["python", "-m", "consoomer_bot.bot"]
