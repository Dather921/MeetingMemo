#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单的 HTTP 静态文件服务器
用于为 VLM 提供视频文件访问
"""
import os
import sys
import argparse
from http.server import HTTPServer, SimpleHTTPRequestHandler
import socket

def get_local_ip():
    """获取本地 IP 地址"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        return local_ip
    except:
        return "localhost"


def run_server(port: int, directory: str):
    """启动静态文件服务器"""
    # 切换到指定目录
    os.chdir(directory)

    # 创建自定义请求处理器
    class CORSRequestHandler(SimpleHTTPRequestHandler):
        def end_headers(self):
            # 添加 CORS 头，允许跨域访问
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            super().end_headers()

        def log_message(self, format, *args):
            # 自定义日志格式
            print(f"[{self.log_date_time_string()}] {format % args}")

        def do_GET(self):
            """处理 GET 请求，忽略 BrokenPipe 错误"""
            try:
                super().do_GET()
            except BrokenPipeError:
                # 客户端提前关闭连接（正常，忽略）
                pass

        def copyfile(self, source, outputfile):
            """覆盖 copyfile 方法，忽略传输中断错误"""
            try:
                super().copyfile(source, outputfile)
            except (BrokenPipeError, ConnectionResetError):
                # 客户端提前关闭连接（正常，忽略）
                pass

    # 创建服务器
    server_address = ('0.0.0.0', port)
    httpd = HTTPServer(server_address, CORSRequestHandler)

    local_ip = get_local_ip()
    print(f"")
    print("=" * 70)
    print(f"静态文件服务器启动成功！")
    print("=" * 70)
    print(f"")
    print(f"服务地址:")
    print(f"  - 本地访问: http://localhost:{port}")
    print(f"  - 局域网访问: http://{local_ip}:{port}")
    print(f"  - 外部访问: http://<your-ip>:{port}")
    print(f"")
    print(f"服务目录: {os.path.abspath(directory)}")
    print(f"")
    print(f"示例 URL:")
    print(f"  http://<your-ip>:{port}/video.mp4")
    print(f"")
    print(f"按 Ctrl+C 停止服务器")
    print("=" * 70)
    print(f"")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
        sys.exit(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="简单的 HTTP 静态文件服务器")
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="端口号（默认: 5000）"
    )
    parser.add_argument(
        "--dir",
        type=str,
        default=".",
        help="服务目录（默认: 当前目录）"
    )

    args = parser.parse_args()

    run_server(args.port, args.dir)
