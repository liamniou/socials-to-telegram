FROM python:3.15

WORKDIR /app

# ffmpeg merges separate video/audio streams (e.g. Reddit)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY ./app/requirements.txt ./

RUN pip install -r requirements.txt

COPY ./app ./

ENTRYPOINT ["python"]

CMD ["main.py"]
