# 🎵 有云转晴播放器（YouYun Player）

一个可以自己部署的网页音乐播放器，可以嵌入任意网页，数据和服务完全归你自己。

- **前台播放器**：悬浮在网页左下角，一行脚本嵌入任意网页；歌单、搜索、歌词同步滚动、顺序/随机/单曲循环、进度拖动、音量控制
- **管理后台**：登录后可添加 / 编辑 / 删除 / 排序歌曲，改播放器名字；歌曲支持「远程地址」（如 AList 直链）和「直接上传 mp3 + 歌词文件」两种方式；支持 JSON 批量导入（同名自动去重）
- **主题切换**：后台设置里可切换 4 种播放器主题——深蓝黑 / 纯白浅色 / 薄荷绿 / 紫夜，保存后前台刷新即生效
- **自定义背景图**：后台设置里可填图片地址或直接上传自己的图片作播放器背景，还有「遮罩浓度」滑杆——图太花时把浓度调高，文字照样清楚
- **网页底部歌词条**：播放时在页面最下方显示当前歌词（整页宽度，随播放实时滚动到当前句），后台设置里可开关
- **播放器位置**：后台设置里可选左下 / 右下 / 左上 / 右上四个角，保存后前台刷新即生效
- **隐藏播放器**：播放器右上角有「—」按钮，点一下整个播放器收起，只在角落留一个蓝色音符小按钮，点它恢复（隐藏时音乐和底部歌词条照常）
- **自动播放**：后台设置里可开启，打开网页自动从第一首播放（浏览器拦截自动播放时，用户第一次点击页面任意处即自动开播）
- **数据自持**：SQLite 数据库 + 本地文件，全部存在 `data/` 目录，Docker volume 持久化，不依赖任何第三方服务

## ✨ 快速部署

### ⚡ Docker Compose（推荐）

```bash
docker compose up -d
```

或使用以下完整 compose 文件（无需 `build`，直接使用 Docker Hub 镜像）：

```yaml
services:
  player:
    image: ywsj/youyun-player:latest
    container_name: youyun-player
    restart: always
    ports:
      - "8080:8080"
    environment:
      ADMIN_PASSWORD: "admin123"   # ⚠️ 示例密码，部署前务必改成你自己的密码
      SITE_NAME: "有云转晴播放器"
      TZ: Asia/Shanghai
    volumes:
      - ./data:/data
```

启动后：
- 演示首页 / 播放器：`http://你的服务器:8080/`
- 管理后台：`http://你的服务器:8080/admin`

### 🐋 Docker Run

```bash
# ⚠️ 示例密码 admin123，部署前务必改成你自己的密码
docker run -d \
  -p 8080:8080 \
  -v ./data:/data \
  -e TZ=Asia/Shanghai \
  -e ADMIN_PASSWORD=admin123 \
  --restart=always \
  --name youyun-player \
  ywsj/youyun-player:latest
```

### 📦 直接拉取镜像

```bash
docker pull ywsj/youyun-player:latest
```

镜像已在 Docker Hub 发布：`https://hub.docker.com/r/ywsj/youyun-player`

## 🚀 使用方法

1. **首次访问**：打开 `http://你的IP:8080`，播放器悬浮在左下角
2. **管理后台登录**：打开 `http://你的IP:8080/admin`，默认密码 `admin123`，首次务必修改
3. **添加歌曲**：
   - 后台「添加歌曲」可输入远程地址（mp3/flac/m4a/ogg/wav 直链）或上传文件
   - 支持 LRC 歌词粘贴或上传 `.lrc` 文件
   - 可批量导入 JSON（格式见 `data/seed.json`）
4. **设置主题/背景/位置**：后台「设置」里一站式配置
5. **嵌入到自己的网页**：把以下脚本放在任意网页的 `</body>` 前（换成你自己的域名/地址）：

```html
<script src="http://你的服务器:8080/player.js"></script>
```

播放器会悬浮在页面左下角，歌单实时从后台读取。

## 🛠️ 技术栈

- **后端**：Flask (Python 3.12) + SQLite
- **前端**：原生 JS / HTML / CSS（无依赖）
- **容器**：Docker + multi-arch (amd64/arm64)
- **部署**：Docker Hub `ywsj/youyun-player:latest`

## 📁 项目结构

```
youyun-player/
├── app.py                 # Flask 主应用 (347行)
├── Dockerfile             # 多平台镜像构建
├── docker-compose.yml     # compose 文件 (无 build，直接 pull 镜像)
├── requirements.txt       # pip 依赖
├── .dockerignore        # 排除 data/ 等敏感目录
├── static/               # 静态资源
│   ├── player.js         # 嵌入式播放器 (281行)
│   ├── index.html        # 演示首页
│   ├── admin.html        # 管理后台
│   └── login.html        # 登录页
├── data/                 # 持久化数据目录 ( .gitignore + .dockerignore )
│   └── seed.json         # 首次启动导入的种子歌单
└── .github/              # CI/CD 自动化构建
    └── workflows/
        └── docker.yml
```

## 📦 部署备忘录

| 步骤 | 命令 |
|------|------|
| 1. 拉取镜像 | `docker pull ywsj/youyun-player:latest` |
| 2. 启动服务 | `docker compose up -d`  或 `docker run -d ...` |
| 3. 设置密码 | 后台登录 `admin123` → 修改为自定义密码 |
| 4. 添加歌曲 | 后台添加 / 远程直链 / JSON 批量导入 |
| 5. 配置主题 | 后台「设置」→主题/背景/位置 |
| 6. 嵌入网页 | 前台放一行 `<script src="...">` |

## 🔧 环境变量说明

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ADMIN_PASSWORD` | `admin123` | 后台登录密码，**部署时务必修改** |
| `SITE_NAME` | `有云转晴播放器` | 播放器默认名字（后台设置里也能改） |
| `PORT` | `8080` | 监听端口 |
| `DATA_DIR` | `./data` | 数据库与上传文件目录（Docker 里固定为 `/data` 并挂 volume） |
| `TZ` | - | 容器内时区，建议设为 `Asia/Shanghai` |

## 🎨 演示预览

播放器（悬浮在网页左下角，展开歌列）：
![播放器](docs/player.png)

歌词同步滚动：
![歌词](docs/player-lyrics.png)

播放时显示歌曲自己的封面：
![歌曲封面](docs/player-cover.png)

主题切换（薄荷绿）：
![主题](docs/player-theme.png)

自定义背景图：
![自定义背景](docs/player-bg.png)

网页底部歌词条（播放时显示当前歌词）：
![底部歌词条](docs/player-lrcbar.png)

管理后台（设置、主题、背景图、加歌都在这里）：
![管理后台](docs/admin.png)

## 📄 许可证

[MIT](LICENSE)

---

*该项目遵循 yyzq-cf 自研开源项目规范，双平台镜像已发布至 Docker Hub，CI 自动构建 amd64 + arm64。*