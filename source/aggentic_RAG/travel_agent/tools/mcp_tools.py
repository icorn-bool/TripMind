"""
MCP工具封装 - 基于client.py实现
"""
from langchain_core.tools import Tool
from typing import Optional, Dict, Any, List
from contextlib import AsyncExitStack
import json
import os
import ssl
import httpx
from pathlib import Path
import sys
import warnings

# suppress async generator warnings
warnings.filterwarnings('ignore', category=RuntimeWarning, message='.*async_generator.*')
warnings.filterwarnings('ignore', category=RuntimeWarning, message='.*generator didn\'t stop.*')

# 尝试导入agents.mcp，如果失败提供详细错误
try:
    from agents.mcp import (
        MCPServerSse,
        MCPServerStreamableHttp,
        MCPServerStreamableHttpParams,
    )
except ImportError as e:
    print(f"\n❌ 导入agents.mcp失败: {e}")
    print(f"🔍 Python解释器: {sys.executable}")
    print(f"🔍 sys.path前5项:")
    for i, p in enumerate(sys.path[:5]):
        print(f"  {i+1}. {p}")
    
    # 尝试查找agents包是否存在
    try:
        import agents
        print(f"✅ agents包找到: {agents.__file__}")
        print(f"❌ 但agents.mcp模块不存在")
    except ImportError:
        print(f"❌ agents包未安装")
    
    raise ImportError(
        f"\n\nopenai-agents包未正确安装或agents.mcp模块不可用\n"
        f"Python: {sys.executable}\n"
        f"请运行: pip install openai-agents"
    ) from e

from ..config.settings import PROJECT_ROOT, MCP_CONFIG_PATH

# 绕过代理直连ModelScope（避免VPN代理导致SSL问题）
os.environ['NO_PROXY'] = os.environ.get('NO_PROXY', '') + ',modelscope.net,api-inference.modelscope.net'

# Keep the legacy function name for import compatibility; TLS is verified.
def create_insecure_httpx_client():
    """Create a TLS-verifying client."""
    return httpx.AsyncClient(
        verify=True,
        timeout=60.0,  # 增加超时时间到60秒
        limits=httpx.Limits(max_keepalive_connections=10, max_connections=20)  # 增加连接池
    )


def create_streamable_http_httpx_client(
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout | None = None,
    auth: httpx.Auth | None = None,
):
    """TLS-verifying factory compatible with agents MCP Streamable HTTP."""
    kwargs: dict = {"verify": True, "follow_redirects": True}
    if timeout is not None:
        kwargs["timeout"] = timeout
    if headers is not None:
        kwargs["headers"] = headers
    if auth is not None:
        kwargs["auth"] = auth
    return httpx.AsyncClient(**kwargs)


class MCPToolManager:
    """MCP工具管理器 - 管理所有MCP服务器连接"""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or MCP_CONFIG_PATH
        self.mcp_servers = {}
        self.exit_stack = None
        
    async def initialize(self):
        """初始化所有MCP服务器连接"""
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"MCP配置文件不存在: {self.config_path}")
        
        with open(self.config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        self.exit_stack = AsyncExitStack()
        
        for server_conf in config.get("mcp_servers", []):
            name = server_conf.get("name")
            url = (server_conf.get("url") or "").strip()
            if not url:
                print(f"⚠️ 警告: 服务器 {name} 缺少URL，跳过")
                continue
            # 修复 https://host//path → https://host/path
            if "://" in url:
                scheme, rest = url.split("://", 1)
                rest = "/".join(p for p in rest.split("/") if p)
                url = f"{scheme}://{rest}"

            transport = (
                server_conf.get("transport")
                or server_conf.get("type")
                or "sse"
            )
            transport = str(transport).lower().replace("-", "_")

            try:
                if transport in ("streamable_http", "http"):
                    server = await self.exit_stack.enter_async_context(
                        MCPServerStreamableHttp(
                            params=MCPServerStreamableHttpParams(
                                url=url,
                                httpx_client_factory=create_streamable_http_httpx_client,
                            ),
                            name=name,
                            client_session_timeout_seconds=10.0,
                        )
                    )
                else:
                    server = await self.exit_stack.enter_async_context(
                        MCPServerSse(name=name, params={"url": url})
                    )
                self.mcp_servers[name] = server
            except Exception as e:
                print(f"⚠️ MCP 连接失败 [{name}] {url}: {e}")
        # Direct REST is an alternative transport behind the existing tool registry.
        amap_key = os.getenv("AMAP_WEB_SERVICE_KEY", "")
        if amap_key and "Gaode Server" not in self.mcp_servers:
            from .amap_adapter import AmapRestAdapter
            self.mcp_servers["Gaode Server"] = AmapRestAdapter(amap_key)
    
    async def call_tool(self, server_name: str, tool_name: str, **kwargs) -> str:
        """
        调用MCP工具（单次调用，超时 8 秒）

        重试和降级由外层 @resilient_tool 装饰器处理。
        """
        if server_name not in self.mcp_servers:
            return json.dumps({
                "error": f"MCP服务器 {server_name} 未连接",
                "available_servers": list(self.mcp_servers.keys())
            }, ensure_ascii=False)

        import asyncio
        try:
            result = await asyncio.wait_for(
                self.mcp_servers[server_name].call_tool(tool_name, arguments=kwargs),
                timeout=8.0,
            )

            # 处理 MCP 返回的 CallToolResult 对象
            if hasattr(result, 'content'):
                content = result.content
                if isinstance(content, list) and len(content) > 0:
                    return content[0].text if hasattr(content[0], 'text') else str(content[0])
                elif isinstance(content, str):
                    return content
                else:
                    return json.dumps(content, ensure_ascii=False, indent=2)
            else:
                return json.dumps(result, ensure_ascii=False, indent=2, default=str)

        except asyncio.TimeoutError:
            print(f"  ⏱️ MCP超时(8s): {server_name}.{tool_name}")
            return json.dumps({"error": f"MCP调用超时: {server_name}.{tool_name}", "timeout": True}, ensure_ascii=False)

        except Exception as e:
            error_str = str(e).lower()
            # 连接断开类错误：尝试重连一次
            if any(kw in error_str for kw in ["peer closed", "connection", "timeout", "reset", "eof"]):
                print(f"  🔄 MCP连接异常，尝试重连: {server_name}")
                try:
                    await self._reconnect_server(server_name)
                    result = await asyncio.wait_for(
                        self.mcp_servers[server_name].call_tool(tool_name, arguments=kwargs),
                        timeout=8.0,
                    )
                    if hasattr(result, 'content'):
                        content = result.content
                        if isinstance(content, list) and len(content) > 0:
                            return content[0].text if hasattr(content[0], 'text') else str(content[0])
                        elif isinstance(content, str):
                            return content
                    return json.dumps(result, ensure_ascii=False, indent=2, default=str)
                except Exception:
                    pass

            print(f"  ❌ MCP错误: {server_name}.{tool_name} - {type(e).__name__}: {str(e)[:100]}")
            return json.dumps({"error": f"MCP调用失败: {str(e)[:200]}", "server": server_name, "tool": tool_name}, ensure_ascii=False)
    
    async def _reconnect_server(self, server_name: str):
        """断开并重新连接指定的 MCP 服务器"""
        try:
            old = self.mcp_servers.pop(server_name, None)
            if old:
                try:
                    await old.close()
                except Exception:
                    pass

            # 重新读取配置并连接
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            for server_conf in config.get("mcp_servers", []):
                if server_conf.get("name") == server_name:
                    url = (server_conf.get("url") or "").strip()
                    if not url:
                        continue
                    transport = str(server_conf.get("transport", "sse")).lower().replace("-", "_")
                    if transport in ("streamable_http", "http"):
                        server = await self.exit_stack.enter_async_context(
                            MCPServerStreamableHttp(
                                params=MCPServerStreamableHttpParams(
                                    url=url,
                                    httpx_client_factory=create_streamable_http_httpx_client,
                                ),
                                name=server_name,
                                client_session_timeout_seconds=10.0,
                            )
                        )
                    else:
                        server = await self.exit_stack.enter_async_context(
                            MCPServerSse(name=server_name, params={"url": url})
                        )
                    self.mcp_servers[server_name] = server
                    print(f"  ✅ MCP重连成功: {server_name}")
                    return
        except Exception as e:
            print(f"  ❌ MCP重连失败: {server_name} - {e}")

    async def list_tools(self, server_name: str) -> List[str]:
        """列出指定服务器的可用工具"""
        if server_name not in self.mcp_servers:
            return []
        
        try:
            tools = await self.mcp_servers[server_name].list_tools()
            tool_names = []
            for tool in tools:
                if hasattr(tool, 'name'):
                    tool_names.append(tool.name)
                elif hasattr(tool, 'function') and hasattr(tool.function, 'name'):
                    tool_names.append(tool.function.name)
                elif isinstance(tool, dict) and 'name' in tool:
                    tool_names.append(tool['name'])
                else:
                    tool_names.append(str(tool))
            return tool_names
        except Exception as e:
            print(f"获取工具列表失败: {e}")
            return []
    
    async def cleanup(self):
        """清理资源"""
        if self.exit_stack:
            try:
                await self.exit_stack.aclose()
            except Exception:
                pass
            self.exit_stack = None
        self.mcp_servers.clear()


# 全局MCP管理器实例
_mcp_manager = None


async def get_mcp_manager() -> MCPToolManager:
    """获取全局MCP管理器实例"""
    global _mcp_manager
    if _mcp_manager is None:
        _mcp_manager = MCPToolManager()
        await _mcp_manager.initialize()
    return _mcp_manager


async def shutdown_mcp_manager() -> None:
    """关闭 MCP 连接并清空单例。在每次 asyncio.run 结束前调用，避免 streamable_http 清理阶段跨任务报错。"""
    global _mcp_manager
    if _mcp_manager is None:
        return
    try:
        await _mcp_manager.cleanup()
    except Exception:
        pass
    _mcp_manager = None


def create_12306_tool(manager: MCPToolManager) -> Tool:
    """创建12306工具 - 获取当前日期"""
    
    async def get_current_date() -> str:
        """获取当前日期
        
        Returns:
            当前日期 (YYYY-MM-DD格式)
        """
        return await manager.call_tool(
            "12306 Server",
            "get-current-date"
        )
    
    return Tool(
        name="12306获取日期",
        description="获取当前日期，用于查询火车票等操作",
        func=lambda *args, **kwargs: "请使用异步调用",
        coroutine=get_current_date
    )


def create_gaode_tool(manager: MCPToolManager) -> Tool:
    """创建高德地图地理编码工具"""
    
    async def geocode_address(address: str) -> str:
        """地理编码 - 将地址转换为经纬度
        
        Args:
            address: 地址名称（如"北京天安门"）
            
        Returns:
            地理编码结果（包含经纬度、行政区划等）
        """
        return await manager.call_tool(
            "Gaode Server",
            "maps_geo",
            address=address
        )
    
    return Tool(
        name="高德地图",
        description="将地址转换为经纬度坐标。输入: address(地址名称)",
        func=lambda *args, **kwargs: "请使用异步调用",
        coroutine=geocode_address
    )


async def get_all_mcp_tools() -> List[Tool]:
    """获取所有MCP工具"""
    manager = await get_mcp_manager()
    
    return [
        create_12306_tool(manager),
        create_gaode_tool(manager),
    ]
