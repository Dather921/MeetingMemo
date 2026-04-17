#!/bin/bash
# api_service.sh - API 服务管理脚本
# 用于快速启动、停止、重启 API 服务

set -e

# 配置
SERVICE_NAME="API服务"
PYTHON_BIN="python3"
HOST="0.0.0.0"
PORT="8000"
WORK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$WORK_DIR/.api_service.pid"

# 获取进程 PID
get_pid() {
    if [ -f "$PID_FILE" ]; then
        cat "$PID_FILE"
    fi
}

# 检查服务是否运行
is_running() {
    local pid=$(get_pid)
    if [ -n "$pid" ]; then
        if ps -p "$pid" > /dev/null 2>&1; then
            return 0  # 运行中
        else
            rm -f "$PID_FILE"  # PID 文件过期，删除
            return 1  # 未运行
        fi
    fi

    # 尝试通过端口查找
    local port_pid=$(lsof -ti :$PORT 2>/dev/null || netstat -tlnp 2>/dev/null | grep ":$PORT " | awk '{print $7}' | cut -d'/' -f1)
    if [ -n "$port_pid" ]; then
        echo $port_pid > "$PID_FILE"
        return 0  # 运行中
    fi

    return 1  # 未运行
}

# 启动服务
start() {
    echo "==> 启动 $SERVICE_NAME..."

    if is_running; then
        local pid=$(get_pid)
        echo "✗ $SERVICE_NAME 已经在运行 (PID: $pid)"
        echo "  如需重启，请使用: $0 restart"
        exit 1
    fi

    cd "$WORK_DIR"

    # 激活 conda 环境并启动
    echo "  工作目录: $WORK_DIR"
    echo "  监听地址: $HOST:$PORT"
    echo "  正在启动..."

    nohup "$PYTHON_BIN" -m uvicorn api.main:app \
        --host "$HOST" \
        --port "$PORT" \
        > logs/api_service.log 2>&1 &

    local pid=$!
    echo $pid > "$PID_FILE"

    # 等待启动
    sleep 2

    if is_running; then
        echo "✓ $SERVICE_NAME 启动成功 (PID: $pid)"
        echo "  日志文件: logs/api_service.log"
        echo "  访问地址: http://localhost:$PORT"
        echo ""
        echo "查看实时日志:"
        echo "  tail -f logs/api_service.log"
    else
        echo "✗ $SERVICE_NAME 启动失败，请查看日志:"
        echo "  cat logs/api_service.log"
        exit 1
    fi
}

# 停止服务
stop() {
    echo "==> 停止 $SERVICE_NAME..."

    if ! is_running; then
        echo "✗ $SERVICE_NAME 未运行"
        rm -f "$PID_FILE"
        exit 0
    fi

    local pid=$(get_pid)
    echo "  正在停止 (PID: $pid)..."

    # 优雅停止
    kill "$pid" 2>/dev/null || true

    # 等待进程结束
    local count=0
    while is_running && [ $count -lt 10 ]; do
        sleep 1
        count=$((count + 1))
        echo -n "."
    done
    echo ""

    # 如果还没停止，强制终止
    if is_running; then
        echo "  强制终止..."
        kill -9 "$pid" 2>/dev/null || true
        sleep 1
    fi

    if is_running; then
        echo "✗ 停止失败"
        exit 1
    else
        rm -f "$PID_FILE"
        echo "✓ $SERVICE_NAME 已停止"
    fi
}

# 重启服务
restart() {
    echo "==> 重启 $SERVICE_NAME..."
    stop
    sleep 1
    start
}

# 查看状态
status() {
    echo "==> $SERVICE_NAME 状态:"
    echo ""

    if is_running; then
        local pid=$(get_pid)
        echo "  状态: 运行中 ✓"
        echo "  PID: $pid"
        echo "  端口: $PORT"

        # 显示内存和 CPU 使用
        local mem=$(ps -p "$pid" -o rss= 2>/dev/null | awk '{printf "%.1f MB", $1/1024}')
        local cpu=$(ps -p "$pid" -o %cpu= 2>/dev/null)
        echo "  内存: $mem"
        echo "  CPU: ${cpu}%"
        echo ""

        # 显示最近的日志
        echo "  最近日志 (最后5行):"
        tail -5 logs/api.log 2>/dev/null | sed 's/^/    /' || echo "    (暂无日志)"
    else
        echo "  状态: 未运行 ✗"
        echo ""
        echo "启动服务:"
        echo "  $0 start"
    fi
}

# 查看日志
logs() {
    local lines=${1:-50}

    if is_running; then
        echo "==> 显示最近 $lines 行日志 (Ctrl+C 退出):"
        echo ""
        tail -f -n "$lines" logs/api.log
    else
        echo "==> 显示最近 $lines 行日志:"
        echo ""
        tail -n "$lines" logs/api.log
    fi
}

# 显示帮助
usage() {
    echo "用法: $0 <command>"
    echo ""
    echo "命令:"
    echo "  start    启动服务"
    echo "  stop     停止服务"
    echo "  restart  重启服务"
    echo "  status   查看状态"
    echo "  logs     查看日志 [行数，默认50]"
    echo "  help     显示帮助"
    echo ""
    echo "示例:"
    echo "  $0 start           # 启动服务"
    echo "  $0 stop            # 停止服务"
    echo "  $0 restart         # 重启服务"
    echo "  $0 status          # 查看状态"
    echo "  $0 logs            # 查看实时日志"
    echo "  $0 logs 100        # 查看最近100行日志"
}

# 主逻辑
case "${1:-}" in
    start)
        start
        ;;
    stop)
        stop
        ;;
    restart)
        restart
        ;;
    status)
        status
        ;;
    logs)
        logs "${2:-50}"
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        echo "✗ 未知命令: ${1:-}"
        echo ""
        usage
        exit 1
        ;;
esac
