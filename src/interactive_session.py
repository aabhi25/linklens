import asyncio
import base64
import json
import time
from typing import Dict, Optional, Callable
from playwright.async_api import Page

class InteractiveSession:
    """Manages live browser screenshots and user input for manual intervention"""
    
    def __init__(self, page: Page, job_id: str, websocket_manager, reporter=None):
        self.page = page
        self.job_id = job_id
        self.websocket_manager = websocket_manager
        self.reporter = reporter
        
        # Session state
        self.active = False
        self.screenshot_task = None
        self.resume_event = asyncio.Event()
        self.session_timeout = 600  # 10 minutes
        self.screenshot_interval = 0.5  # 2 FPS
        self.start_time = None
        
    async def start_session(self, reason: str):
        """Start interactive session for manual intervention"""
        if self.active:
            return
            
        self.active = True
        self.start_time = time.time()
        self.resume_event.clear()
        
        # Notify via WebSocket
        if self.reporter:
            await self.reporter.emit('manual_intervention_required', {
                'message': f'Manual intervention needed: {reason}',
                'reason': reason,
                'session_started': True
            })
            
        # Start screenshot streaming
        self.screenshot_task = asyncio.create_task(self._screenshot_loop())
        
        # Wait for resume signal or timeout
        try:
            await asyncio.wait_for(self.resume_event.wait(), timeout=self.session_timeout)
            await self.stop_session('resumed')
            return 'resumed'
        except asyncio.TimeoutError:
            await self.stop_session('timeout')
            return 'timeout'
            
    async def stop_session(self, reason: str):
        """Stop interactive session"""
        if not self.active:
            return
            
        self.active = False
        
        # Cancel screenshot task
        if self.screenshot_task:
            self.screenshot_task.cancel()
            try:
                await self.screenshot_task
            except asyncio.CancelledError:
                pass
            self.screenshot_task = None
            
        # Notify session stopped
        if self.reporter:
            await self.reporter.emit('interactive_stopped', {
                'message': f'Interactive session ended: {reason}',
                'reason': reason
            })
            
    async def _screenshot_loop(self):
        """Continuously capture and stream screenshots"""
        try:
            while self.active:
                if not self.page:
                    await asyncio.sleep(self.screenshot_interval)
                    continue
                    
                try:
                    # Capture screenshot
                    screenshot_bytes = await self.page.screenshot(
                        type='jpeg',
                        quality=80,
                        full_page=False
                    )
                    
                    # Get viewport info
                    viewport = await self.page.evaluate('''() => ({
                        width: window.innerWidth,
                        height: window.innerHeight,
                        scrollX: window.scrollX,
                        scrollY: window.scrollY
                    })''')
                    
                    # Encode and send
                    image_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')
                    
                    message = {
                        'job_id': self.job_id,
                        'type': 'interactive_frame',
                        'data': {
                            'image': image_b64,
                            'viewport': viewport,
                            'timestamp': time.time()
                        }
                    }
                    
                    await self.websocket_manager.broadcast_interactive(self.job_id, message)
                    
                except Exception as e:
                    if self.reporter:
                        await self.reporter.emit('interactive_error', {
                            'message': f'Screenshot error: {str(e)}'
                        })
                        
                await asyncio.sleep(self.screenshot_interval)
                
        except asyncio.CancelledError:
            pass
            
    async def handle_command(self, command: Dict):
        """Handle user input command"""
        if not self.active or not self.page:
            return
            
        try:
            cmd_type = command.get('type')
            
            if cmd_type == 'click':
                x, y = command.get('x', 0), command.get('y', 0)
                await self.page.mouse.click(x, y)
                
            elif cmd_type == 'dblclick':
                x, y = command.get('x', 0), command.get('y', 0)
                await self.page.mouse.dblclick(x, y)
                
            elif cmd_type == 'type':
                text = command.get('text', '')
                await self.page.keyboard.type(text)
                
            elif cmd_type == 'key':
                key = command.get('key', '')
                await self.page.keyboard.press(key)
                
            elif cmd_type == 'scroll':
                delta_y = command.get('deltaY', 0)
                await self.page.mouse.wheel(0, delta_y)
                
            elif cmd_type == 'move':
                x, y = command.get('x', 0), command.get('y', 0)
                await self.page.mouse.move(x, y)
                
            elif cmd_type == 'paste':
                text = command.get('text', '')
                # Clear existing content and paste
                await self.page.keyboard.press('Control+a')
                await self.page.keyboard.type(text)
                
            elif cmd_type == 'resume':
                # Signal resume
                self.resume_event.set()
                
            elif cmd_type == 'cancel':
                # Signal cancel/timeout
                await self.stop_session('cancelled')
                
        except Exception as e:
            if self.reporter:
                await self.reporter.emit('interactive_error', {
                    'message': f'Command error: {str(e)}'
                })