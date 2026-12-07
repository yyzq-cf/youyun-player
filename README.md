# 🎵 有云转晴播放器（YouYun Player）

一个可以自己部署的网页音乐播放器，可以嵌入任意网页，数据和服务完全归你自己。

## ✨ 核心特性

- **前台悬浮播放器**：一行脚本嵌入任意网页（支持 `defer`，放 `<head>` 或 `</body>` 前均可）；歌单、搜索、歌词同步滚动、顺序/列表/随机/单曲循环、播放 / 暂停 / 停止、进度拖动、音量控制
- **管理后台**：登录后可添加 / 编辑 / 删除 / 排序歌曲；支持「远程地址」（如 AList 直链）和「直接上传 mp3 + 歌词文件」；支持 JSON 批量导入（同名自动去重）
- **🔒 安全加固**：首次访问强制初始化管理员账号（用户名 + 邮箱 + 密码），scrypt 密码哈希、TOTP 二步验证、登录暴力破解锁定（按「IP」+「用户名&IP 组合」锁定，别人在别的 IP 上试错不会锁住你；验证码错误同样按 IP 累计）；改密码后旧会话立即失效；JSON/上传请求体限长；后台页面禁止被 iframe 嵌套并带 CSP / nosniff / HSTS
- **🛡️ 域名白名单授权**：独立后台模块，只有白名单内的域名才能加载播放器；命中不在名单的站点时，歌单与音频接口会直接返回 403（浏览器嵌入场景），未授权域名还会播放提示语音；支持逐条增删改 + 批量添加 + 批量删除（全选/勾选）
- **🌐 嵌入站点统计**：后台直接看到「谁在用你的播放器」——自动记录每个加载过播放器的域名、首次发现 / 最近活跃时间、加载次数、来源页与 UA；未授权站点可一键「加白」，白名单为空时显示「未限制」
- **🎧 实时收听**：后台「嵌入站点 → 实时收听」显示每个站点当前正在听哪首歌、播放进度（每秒刷新，按心跳时间推算）、播放/暂停状态和在线人数；播放器每 10 秒心跳，5 分钟无心跳自动消失，只保留实时状态不存历史
- **📊 数据报表**：歌曲 Top 100、热门歌手、地域排行（国内按省 / 国外按国家，离线 IP 库解析）、播放趋势柱状图；支持最近 24 小时 / 7 天 / 30 天 / 全部时间四个维度
- **🎤 逐字卡拉OK歌词**：底部歌词条唱到哪个字哪个字跳起高亮，节奏可配置（开关 + 每字速度 80-600ms），句间音乐自动静止
- **📂 本地音乐库一键扫描**：挂载自定义音乐目录，后台一键递归扫描（支持子目录、常见音频格式、同名 `.lrc` 歌词、内嵌专辑封面），自动识别歌曲名/歌手/专辑并入库
- **🎨 主题 / 背景 / 位置**：4 种主题（深蓝黑 / 纯白浅色 / 薄荷绿 / 紫夜）；自定义背景图（URL 或上传）+ 遮罩浓度滑杆；播放器四角位置可调
- **📝 歌词自定义**：字号、颜色（含渐变）、字体、加粗、描边/发光效果、背景透明
- **版本号显示**：后台头部徽章 + 前台页脚自动显示当前版本
- **数据自持**：SQLite + 本地文件，全部存在 `data/` 目录，Docker volume 持久化，不依赖第三方服务

## 🚀 快速部署

### ⚡ Docker Compose（推荐）

```bash
docker compose up -d
```

完整 compose 文件（无需 `build`，直接使用 Docker Hub 镜像）：

```yaml
services:
  player:
    image: ywsj/youyun-player:latest
    container_name: youyun-player
    restart: always
    ports:
      - "8080:8080"
    environment:
      SITE_NAME: "有云转晴播放器"
      TZ: Asia/Shanghai
      MUSIC_DIR: "/music"   # 容器内音乐库路径, 对应下方挂载的本地音乐目录
    volumes:
      - ./data:/data        # 数据库 + 上传的歌曲都存在这里，不会丢
      - ./music:/music      # 本地音乐目录(可含子目录、歌词 .lrc、内嵌封面),后台一键扫描识别
```

启动后：

- 演示首页 / 播放器：`http://你的服务器:8080/`
- 管理后台：`http://你的服务器:8080/admin`（首次访问自动进入初始化向导，创建管理员账号）

### 🐋 Docker Run

```bash
docker run -d \
  -p 8080:8080 \
  -v ./data:/data \
  -e TZ=Asia/Shanghai \
  --restart=always \
  --name youyun-player \
  ywsj/youyun-player:latest
```

### 📦 直接拉取镜像

```bash
docker pull ywsj/youyun-player:latest
```

镜像已在 Docker Hub 发布：https://hub.docker.com/r/ywsj/youyun-player

## 🚀 使用方法

1. **首次访问**：打开 `http://你的IP:8080`，播放器悬浮在左下角
2. **初始化管理员账号**：打开 `http://你的IP:8080/admin`，首次自动跳转初始化向导，设置用户名 + 邮箱（可选）+ 密码（至少 6 位）
3. **添加歌曲**：
   - 后台「添加歌曲」可输入远程地址（mp3/flac/m4a/ogg/wav 直链）或上传文件
   - 支持 LRC 歌词粘贴或上传 `.lrc` 文件
   - 可批量导入 JSON（格式见 `data/seed.json`）
4. **设置主题 / 背景 / 位置 / 歌词**：后台「⚙️ 播放器设置」里一站式配置
5. **配置域名白名单**：后台「🛡️ 域名白名单」里逐条/批量管理授权域名
6. **一键扫描本地音乐库**：把音乐文件（mp3/flac/m4a/ogg/wav 等）放入挂载的 `./music` 目录（可建子目录，同名 `.lrc` 歌词自动匹配，音频内嵌封面自动提取），后台「🎵 歌曲管理」点「🔍 一键扫描音乐目录」即可批量入库
7. **嵌入到自己的网页**：把以下脚本放在任意网页的 `<head>` 或 `</body>` 前均可（带 `defer`，放 `<head>` 也能正常生效；换成你自己的域名/地址）：

```html
<script src="http://你的服务器:8080/player.js" defer></script>
```

播放器会悬浮在页面左下角，歌单实时从后台读取。

8. **查看谁在用你的播放器**：后台「🌐 嵌入站点」会自动列出所有加载过 `player.js` 的域名（含首次发现 / 最近活跃 / 加载次数 / 来源页）。未授权站点可一键「加白」；该页数据仅供观测，拦截规则仍以「域名白名单」为准

## 🛠️ 技术栈

- **后端**：Flask (Python 3.12) + SQLite + gunicorn
- **前端**：原生 JS / HTML / CSS（无第三方框架）
- **容器**：Docker + multi-arch（amd64 / arm64）
- **部署**：Docker Hub `ywsj/youyun-player:latest`

## 📁 项目结构

```
youyun-player/
├── app.py                 # Flask 主应用
├── Dockerfile             # 多平台镜像构建
├── docker-compose.yml     # compose 文件（无 build，直接 pull 镜像）
├── requirements.txt       # pip 依赖
├── .dockerignore          # 排除 data/ 等敏感目录
├── static/                # 静态资源
│   ├── player.js          # 嵌入式播放器
│   ├── index.html         # 演示首页
│   ├── admin.html         # 管理后台
│   ├── login.html         # 登录页
│   ├── setup.html         # 初始化向导
│   └── favicon.* / logo-* # 站点图标与 Logo
├── data/                  # 持久化数据目录（.gitignore + .dockerignore）
│   └── seed.json          # 首次启动导入的种子歌单
└── .github/               # CI/CD 自动化构建
    └── workflows/
        └── docker.yml
```

## 🔧 环境变量说明

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `SITE_NAME` | `有云转晴播放器` | 播放器默认名字（后台设置里也能改） |
| `PORT` | `8080` | 监听端口 |
| `DATA_DIR` | `./data` | 数据库与上传文件目录（Docker 里固定为 `/data` 并挂 volume） |
| `MUSIC_DIR` | `/music` | 本地音乐库目录（Docker 里固定为 `/music` 并挂 volume，后台一键扫描从这里递归读取） |
| `TZ` | - | 容器内时区，建议设为 `Asia/Shanghai` |
| `COOKIE_SECURE` | `0` | 设为 `1` 时会话 cookie 只通过 HTTPS 发送（**生产环境反代 https 后建议开启**） |
| `MAX_UPLOAD_MB` | `300` | 单次上传请求体上限（MB），按最大的音频文件调整 |
| `MAX_JSON_KB` | `256` | JSON 接口请求体上限（KB），批量导入单独放宽到 8MB |
| `TRUSTED_PROXIES` | 空 | 反代**不在本机**时（例如另一台机器反代到本机端口），填它的 IP/CIDR（逗号分隔），程序才会信任它传来的 `X-Real-IP`/`X-Forwarded-For`。默认只信任本机与内网 |

## 🔐 安全部署建议

1. **不要把容器端口直接暴露到公网**：用 nginx / Caddy 反代，并只放行反代机器的 IP。
   程序只信任本机/内网反代（或 `TRUSTED_PROXIES` 里列出的反代）传来的 `X-Real-IP`/`XFF`；
   端口直接可达时，攻击者可以伪造来源 IP 干扰登录限频。
2. 反代 https 后设置 `COOKIE_SECURE=1`，并让 nginx 传 `X-Forwarded-Proto: https`（用于自动加 HSTS 头）。
3. 域名白名单是**浏览器级**防护：能挡住其它站点嵌入播放器、直接 fetch 歌单与音频，
   但挡不住会伪造 `Origin`/`Referer` 的脚本（HTTP 头本来就可以伪造）。想彻底私有化，请把播放器放到内网/VPN 后。
4. 开启 TOTP 二步验证，并定期更新镜像（`docker compose pull && docker compose up -d`）。

## 🎨 演示预览

播放器（悬浮在网页左下角，展开歌单）：

![播放器](docs/player.png)

歌词同步滚动：

![歌词](docs/player-lyrics.png)

播放时显示歌曲自己的封面：

![歌曲封面](docs/player-cover.png)

主题切换（薄荷绿）：

![主题](docs/player-theme.png)

自定义背景图：

![自定义背景](docs/player-bg.png)

网页底部歌词条（播放时逐字卡拉OK显示当前歌词）：

![底部歌词条](docs/player-lrcbar.png)

管理后台（设置、主题、背景图、加歌都在这里）：

![管理后台](docs/admin.png)

## 📄 许可证

[MIT](LICENSE)

## ⚠️ 免责声明

本项目仅为**网页音乐播放器**功能框架，提供自托管播放、歌词展示、音乐库管理等技术能力。本项目**不提供、不内置、不传播任何版权音乐内容**。

使用本项目时，请务必遵守您所在地区的法律法规及相关版权规定：

- 您通过本项目播放、上传或管理的所有音频文件、歌词、封面，均应确保拥有合法授权或已取得版权方许可；
- 请勿使用本项目传播、存储任何侵权或违法违规内容；
- 因使用者自行添加的音频内容引发的版权纠纷或法律责任，均由使用者自行承担，与项目作者无关。

**请尊重音乐创作者的劳动成果，支持正版。**

---

*该项目遵循 yyzq-cf 自研开源项目规范，双平台镜像已发布至 Docker Hub，CI 自动构建 amd64 + arm64。*
