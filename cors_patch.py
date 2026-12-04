from flask import Flask, request, session, jsonify, redirect, url_for, send_from_directory, abort, g

# 在所有响应上追加 CORS 头，支持任意网页嵌入播放器脚本
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response
