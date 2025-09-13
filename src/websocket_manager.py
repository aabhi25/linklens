from typing import Dict, Set
from fastapi import WebSocket
import json
import asyncio

class WebSocketManager:
    def __init__(self):
        # job_id -> set of websockets
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        # Interactive sessions for browser control
        self.interactive_connections: Dict[str, Set[WebSocket]] = {}
        
    async def connect(self, websocket: WebSocket, job_id: str):
        """Connect a websocket to a job"""
        await websocket.accept()
        
        if job_id not in self.active_connections:
            self.active_connections[job_id] = set()
            
        self.active_connections[job_id].add(websocket)
        
    def disconnect(self, websocket: WebSocket, job_id: str):
        """Disconnect a websocket from a job"""
        if job_id in self.active_connections:
            self.active_connections[job_id].discard(websocket)
            
            # Clean up empty job connections
            if not self.active_connections[job_id]:
                del self.active_connections[job_id]
                
    async def broadcast(self, job_id: str, message: dict):
        """Broadcast a message to all connected clients for a job"""
        if job_id not in self.active_connections:
            return
            
        # Create a copy of connections to avoid issues during iteration
        connections = self.active_connections[job_id].copy()
        
        for websocket in connections:
            try:
                await websocket.send_text(json.dumps(message))
            except Exception as e:
                # Remove broken connections
                print(f"WebSocket error: {e}")
                self.disconnect(websocket, job_id)
                
    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send a message to a specific websocket"""
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            print(f"WebSocket send error: {e}")
            
    def get_active_connections_count(self, job_id: str) -> int:
        """Get the number of active connections for a job"""
        return len(self.active_connections.get(job_id, set()))
        
    async def connect_interactive(self, websocket: WebSocket, job_id: str):
        """Connect a websocket for interactive browser control"""
        await websocket.accept()
        
        if job_id not in self.interactive_connections:
            self.interactive_connections[job_id] = set()
            
        self.interactive_connections[job_id].add(websocket)
        
    def disconnect_interactive(self, websocket: WebSocket, job_id: str):
        """Disconnect an interactive websocket from a job"""
        if job_id in self.interactive_connections:
            self.interactive_connections[job_id].discard(websocket)
            
            # Clean up empty job connections
            if not self.interactive_connections[job_id]:
                del self.interactive_connections[job_id]
                
    async def broadcast_interactive(self, job_id: str, message: dict):
        """Broadcast a message to all interactive connections for a job"""
        if job_id not in self.interactive_connections:
            return
            
        # Create a copy of connections to avoid issues during iteration
        connections = self.interactive_connections[job_id].copy()
        
        for websocket in connections:
            try:
                await websocket.send_text(json.dumps(message))
            except Exception as e:
                # Remove broken connections
                print(f"Interactive WebSocket error: {e}")
                self.disconnect_interactive(websocket, job_id)