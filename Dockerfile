FROM python:3.12-slim
WORKDIR /app

# 版本号:CI 构建时通过 --build-arg APP_VERSION 注入; 否则用构建时间(vYYYYMMDD-HHMM)
ARG APP_VERSION=""
RUN if [ -n "$APP_VERSION" ]; then echo "$APP_VERSION" > /app/VERSION; \
    else date +v%Y%m%d-%H%M > /app/VERSION; fi
ENV APP_VERSION=${APP_VERSION}

# Install requirements first (pip cache will persist across builds)
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt

# Copy source code and static files
COPY app.py .
COPY static ./static

# data 目录:数据库、上传文件、首次启动的种子歌单都在这里
# 部署时挂 volume 持久化，种子歌单由 data volume 里的 seed.json 自动导入
# music 目录(可选):挂载本地音乐库,后台一键扫描递归识别(子目录/歌词/内嵌封面)
# 离线 IP 地理位置库(ip2region): 用于"听众地域排行"; 下载失败不阻塞构建, 报表会显示"未知"
RUN mkdir -p /app/geo && \
    python -c "import urllib.request as u; [u.urlretrieve('https://raw.githubusercontent.com/lionsoul2014/ip2region/master/data/' + n, '/app/geo/' + n) for n in ('ip2region_v4.xdb', 'ip2region_v6.xdb')]" \
    || echo 'geo db download skipped'

ENV DATA_DIR=/data PORT=8080 MUSIC_DIR=/music
VOLUME /data
EXPOSE 8080
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:8080", "--access-logfile", "-", "app:app"]
