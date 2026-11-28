"""Required SDK tests. Missing dependencies fail collection; no skip or fake SDK."""
import os
import sys
from pathlib import Path
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from leopards_mcp.server import mcp
from leopards_mcp.tools import TOOL_SPECS

@pytest.mark.asyncio
async def test_tools_registered():
    tools = {tool.name: tool for tool in await mcp.list_tools()}
    assert len(tools) == 21
    for handler, read_only in TOOL_SPECS:
        tool=tools[handler.__name__]
        assert tool.annotations.readOnlyHint is read_only
        assert tool.annotations.destructiveHint is (not read_only)
        assert tool.annotations.idempotentHint is read_only
        if not read_only:
            assert 'confirm' in tool.inputSchema['properties']
            assert tool.inputSchema['properties']['confirm']['default'] is False

@pytest.mark.asyncio
async def test_stdio_protocol_and_blocked_calls():
    # No real network: use invalid arguments and blocked mutations only.
    root=Path(__file__).resolve().parents[1]
    env={**os.environ,'PYTHONPATH':str(root/'src'),'LCS_API_KEY':'synthetic-key',
         'LCS_API_PASSWORD':'synthetic-password','LCS_ENV':'staging',
         'LCS_ALLOW_WRITES':'false','LCS_ALLOW_PRODUCTION_WRITES':'false'}
    server=StdioServerParameters(command=sys.executable,args=['-m','leopards_mcp.server'],env=env)
    async with stdio_client(server) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            result=await session.list_tools()
            assert len(result.tools)==21
            for name,args in [('track_shipments',{'cn_numbers':[]}),
                              ('cancel_shipments',{'cn_numbers':['KI123456789'],'confirm':True}),
                              ('cancel_shipments',{'cn_numbers':['KI123456789'],'confirm':'true'}),
                              ('tariff_quote',{'packet_weight':0,'shipment_type':1,'origin_city':1,'destination_city':2,'cod_amount':0})]:
                reply=await session.call_tool(name,args)
                assert reply.isError is True
                assert 'synthetic-password' not in str(reply)


def test_streamable_http_protocol(monkeypatch):
    """Exercise real SDK ASGI endpoint, no external socket or carrier request."""
    from starlette.testclient import TestClient
    from leopards_mcp import tools
    from leopards_mcp.client import Client, Settings
    import httpx
    def carrier(request):
        assert request.url.path=='/api/getAllCities/format/json/'
        return httpx.Response(200,json={'status':1,'error':0,'city_list':[{'id':1,'name':'Synthetic'}]})
    monkeypatch.setattr(tools,'client',lambda:Client(Settings('synthetic-key','synthetic-password'),httpx.MockTransport(carrier)))
    with TestClient(mcp.streamable_http_app(),base_url='http://127.0.0.1:8000') as c:
        headers={'Accept':'application/json, text/event-stream'}
        init=c.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'test','version':'1'}}})
        assert init.status_code==200
        headers['MCP-Protocol-Version']=init.json()['result']['protocolVersion']
        assert c.post('/mcp',headers=headers,json={'jsonrpc':'2.0','method':'notifications/initialized'}).status_code==202
        listed=c.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':2,'method':'tools/list'}).json()
        assert len(listed['result']['tools'])==21
        response=c.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'list_cities','arguments':{}}})
        assert response.status_code==200
        result=response.json()['result']
        assert not result.get('isError',False)
        assert 'Synthetic' in str(result) and 'synthetic-password' not in str(result)
