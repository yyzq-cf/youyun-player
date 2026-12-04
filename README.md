# 有云转晴播放器（YouYun Player）

一个可以自己部署的网页音乐播放器，可以嵌入任意网页，数据和服务完全归你自己：

- **前台播放器**：悬浮在网页左下角，一行脚本嵌入任意网页；歌单、搜索、歌词同步滚动、顺序/随机/单曲循环、进度拖动、音量控制
- **管理后台**：登录后可添加 / 编辑 / 删除 / 排序歌曲，改播放器名字；歌曲支持「远程地址」（如 AList 直链）和「直接上传 mp3 + 歌词文件」两种方式；支持 JSON 批量导入（同名自动去重）
- **主题切换**：后台设置里可切换 4 种播放器主题——深蓝黑 / 纯白浅色 / 薄荷绿 / 紫夜，保存后前台刷新即生效
- **自定义背景图**：后台设置里可填图片地址或直接上传自己的图片作播放器背景，还有「遮罩浓度」滑杆——图太花时把浓度调高，文字照样清楚
- **网页底部歌词条**：播放时在页面最下方显示当前歌词（整页宽度，随播放实时滚动到当前句），后台设置里可开关
- **播放器位置**：后台设置里可选左下 / 右下 / 左上 / 右上四个角，保存后前台刷新即生效
- **隐藏播放器**：播放器右上角有「—」按钮，点一下整个播放器收起，只在角落留一个蓝色音符小按钮，点它恢复（隐藏时音乐和底部歌词条照常）
- **数据自持**：SQLite 数据库 + 本地文件，全部存在 `data/` 目录，Docker volume 持久化，不依赖任何第三方服务

## 效果预览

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

网页底部歌词条（播放时显示当前歌词）：

![底部歌词条](docs/player-lrcbar.png)

管理后台（设置、主题、背景图、加歌都在这里）：

![管理后台](docs/admin.png)

## Docker 部署（推荐）

```bash
git clone https://github.com/<你的账号>/youyun-player.git
cd youyun-player
# 先改 docker-compose.yml 里的 ADMIN_PASSWORD（后台密码）
docker compose up -d --build
```

启动后：

- 演示首页 / 播放器：http://你的服务器:8080/
- 管理后台：http://你的服务器:8080/admin

首次启动会自动导入 `data/seed.json` 里的种子歌单（仓库里自带的是 2 首示例歌，把这个文件换成你自己的歌单 JSON 即可；也可以启动后在后台逐首添加或用「批量导入」）。

## 嵌入到你的网页

把这一行放到任意网页的 `</body>` 前（换成你自己的域名/地址）：

```html
<script src="http://你的服务器:8080/player.js"></script>
```

播放器会出现在页面左下角，歌单实时从后台读取——后台加歌，前台刷新即有，不需要任何额外的「保存/同步」操作。

## 不用 Docker 直接跑

需要 Python 3.10+：

```bash
pip install -r requirements.txt
ADMIN_PASSWORD=你的密码 python app.py
# 打开 http://localhost:8080
```

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `ADMIN_PASSWORD` | `admin123` | 后台登录密码，**部署时务必修改** |
| `SITE_NAME` | `有云转晴播放器` | 播放器默认名字（后台设置里也能改） |
| `PORT` | `8080` | 监听端口 |
| `DATA_DIR` | `./data` | 数据库与上传文件目录（Docker 里固定为 `/data` 并挂 volume） |

## 目录结构

```
app.py                后端（Flask + SQLite，单文件）
static/
  player.js           嵌入式播放器（前台）
  index.html          演示首页
  admin.html          管理后台
  login.html          登录页
data/
  seed.json           首次启动导入的种子歌单（可删除/替换）
  app.db              数据库（运行后生成）
  uploads/            后台上传的音频/歌词文件（运行后生成）
Dockerfile
docker-compose.yml
```

## 说明

- 歌曲地址支持任何可直链访问的 mp3/flac/m4a/ogg/wav 地址（如 AList、对象存储、自己的文件服务器）
- 歌词为 LRC 格式文本，播放器按时间轴同步滚动，点击歌词行可跳转
- 反向代理（Nginx/Caddy）时记得放行上传大小限制（如需上传大文件）
