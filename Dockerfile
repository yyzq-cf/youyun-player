FROM python:3.12-slim
WORKDIR /app

# Install requirements first (pip cache will persist across builds)
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt

# Copy source code and static files
COPY app.py .
COPY static ./static

# data 目录:数据库、上传文件、首次启动的种子歌单都在这里
# 部署时挂 volume 持久化，种子歌单由 data volume 里的 seed.json 自动导入
ENV DATA_DIR=/data PORT=8080
VOLUME /data
EXPOSE 8080
CMD ["python", "app.py"]