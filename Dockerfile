FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt
COPY app.py .
COPY static ./static
# data 目录:数据库、上传文件、首次启动的种子歌单都在这里,部署时挂 volume 持久化
COPY data/seed.json ./data/seed.json
ENV DATA_DIR=/data PORT=8080
VOLUME /data
EXPOSE 8080
CMD ["python", "app.py"]
