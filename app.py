import os
import uuid
import threading
import time
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
lock = threading.Lock()

# 서버 메모리 데이터
users = {}          # {user_id: {'name': str, 'partner': user_id or None, 'last_seen': float}}
waiting_queue = []  # 랜덤 매칭 대기열
chat_rooms = {}     # {room_id: [{'sender_id': str, 'sender_name': str, 'text': str, 'system': bool}]}
user_room = {}      # {user_id: room_id}
posts = []          # [{'id': str, 'author_id': str, 'author_name': str, 'content': str}]
requests_box = {}   # {target_user_id: [{'req_id': str, 'from_id': str, 'from_name': str, 'post_snippet': str}]}

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>재충아 놀자</title>
<style>
  * { box-sizing: border-box; font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif; }
  body {
    margin: 0; background-color: #E3F2FD; color: #1A237E;
    display: flex; justify-content: center; align-items: center; min-height: 100vh;
  }
  .app-container {
    width: 100%; max-width: 440px; height: 640px; background: #E3F2FD;
    border-radius: 18px; box-shadow: 0 8px 24px rgba(3, 155, 229, 0.2);
    display: flex; flex-direction: column; overflow: hidden; border: 2px solid #81D4FA;
  }
  .header {
    background-color: #81D4FA; padding: 14px 16px; display: flex;
    align-items: center; justify-content: space-between; font-weight: bold; color: #1A237E;
  }
  .home-banner {
    background-color: #81D4FA; padding: 38px 20px 28px; text-align: center; color: #FFFFFF;
  }
  .home-banner h1 { margin: 0 0 10px; font-size: 28px; text-shadow: 0 2px 4px rgba(0,0,0,0.1); }
  .home-banner p { margin: 0; color: #1A237E; font-weight: bold; font-size: 14px; }
  .online-badge {
    display: inline-block; margin-top: 10px; background: rgba(255, 255, 255, 0.85);
    color: #0277BD; padding: 5px 14px; border-radius: 20px; font-size: 13px; font-weight: bold;
  }
  .screen { display: none; flex-direction: column; flex: 1; overflow: hidden; }
  .screen.active { display: flex; }

  .menu-area { padding: 32px 32px; display: flex; flex-direction: column; gap: 16px; justify-content: center; flex: 1; }
  .btn-main {
    background-color: #29B6F6; color: white; border: none; border-radius: 12px;
    padding: 18px; font-size: 17px; font-weight: bold; cursor: pointer;
    box-shadow: 0 4px 10px rgba(41, 182, 246, 0.3); transition: 0.2s;
  }
  .btn-main:hover { background-color: #039BE5; }

  .btn-small {
    background: #FFFFFF; color: #1A237E; border: none; border-radius: 8px;
    padding: 7px 12px; font-size: 13px; font-weight: bold; cursor: pointer;
  }
  .btn-small.primary { background: #039BE5; color: #FFFFFF; }

  .chat-box {
    flex: 1; background: #FFFFFF; margin: 12px; border-radius: 12px;
    padding: 14px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px;
  }
  .msg-system { text-align: center; color: #546E7A; font-size: 12px; font-style: italic; margin: 6px 0; }
  .msg-me {
    align-self: flex-end; background: #29B6F6; color: white;
    padding: 9px 13px; border-radius: 14px 14px 2px 14px; max-width: 75%; word-break: break-word; font-size: 14px;
  }
  .msg-partner {
    align-self: flex-start; background: #E1F5FE; color: #1A237E;
    padding: 9px 13px; border-radius: 14px 14px 14px 2px; max-width: 75%; word-break: break-word; font-size: 14px;
  }
  .msg-sender { font-size: 11px; color: #546E7A; margin-bottom: 2px; }
  .chat-input-area { display: flex; gap: 8px; padding: 0 12px 14px; }
  .chat-input-area input {
    flex: 1; padding: 11px; border-radius: 10px; border: 1px solid #81D4FA; font-size: 14px; outline: none;
  }
  .chat-input-area button {
    background: #29B6F6; color: white; border: none; border-radius: 10px; padding: 0 18px; font-weight: bold; cursor: pointer;
  }

  .write-box { background: #FFFFFF; margin: 12px; padding: 10px; border-radius: 12px; border: 1px solid #81D4FA; }
  .write-box textarea {
    width: 100%; height: 64px; border: none; resize: none; outline: none; font-size: 14px;
  }
  .write-box-footer { display: flex; justify-content: flex-end; border-top: 1px solid #E3F2FD; padding-top: 6px; }
  .list-area { flex: 1; overflow-y: auto; padding: 0 12px 12px; display: flex; flex-direction: column; gap: 10px; }
  .card {
    background: #FFFFFF; padding: 12px 14px; border-radius: 12px; border: 1px solid #B3E5FC;
  }
  .card-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
  .author { font-weight: bold; color: #0277BD; font-size: 13px; }
  .content { font-size: 14px; color: #263238; white-space: pre-wrap; word-break: break-word; }
  .btn-req {
    background: #29B6F6; color: white; border: none; border-radius: 6px;
    padding: 5px 10px; font-size: 12px; font-weight: bold; cursor: pointer;
  }
</style>
</head>
<body>
<div class="app-container">

  <!-- 1. 첫 화면 -->
  <div id="screen-home" class="screen active">
    <div class="home-banner">
      <h1>☁️ 재충아 놀자 ☁️</h1>
      <p id="my-profile">접속 중...</p>
      <div class="online-badge" id="online-count">🟢 현재 접속 중: 1명</div>
    </div>
    <div class="menu-area">
      <button class="btn-main" onclick="startRandomChat()">💬 채팅 시작하기</button>
      <button class="btn-main" onclick="openBoard()">📋 게시판</button>
      <button class="btn-main" id="btn-req-home" onclick="openRequests()">💌 요청함 (0)</button>
    </div>
  </div>

  <!-- 2. 채팅방 화면 -->
  <div id="screen-chat" class="screen">
    <div class="header">
      <button class="btn-small" onclick="leaveChat()">← 나가기</button>
      <span id="chat-status">대화 상대 찾는 중...</span>
      <button class="btn-small primary" onclick="startRandomChat()">다음 재충이 찾기 ↻</button>
    </div>
    <div class="chat-box" id="chat-box"></div>
    <div class="chat-input-area">
      <input type="text" id="chat-input" placeholder="메시지를 입력하세요..." onkeydown="if(event.key==='Enter') sendMessage()">
      <button onclick="sendMessage()">전송</button>
    </div>
  </div>

  <!-- 3. 게시판 화면 -->
  <div id="screen-board" class="screen">
    <div class="header">
      <button class="btn-small" onclick="showScreen('home')">← 첫 화면</button>
      <span>📋 재충이 게시판</span>
      <button class="btn-small" onclick="loadBoard()">새로고침</button>
    </div>
    <div class="write-box">
      <textarea id="post-content" placeholder="같이 놀고 싶은 재충이들에게 글을 남겨보세요!"></textarea>
      <div class="write-box-footer">
        <button class="btn-req" onclick="submitPost()">등록</button>
      </div>
    </div>
    <div class="list-area" id="board-list"></div>
  </div>

  <!-- 4. 요청함 화면 -->
  <div id="screen-request" class="screen">
    <div class="header">
      <button class="btn-small" onclick="showScreen('home')">← 첫 화면</button>
      <span>💌 채팅 요청함</span>
      <span style="width: 60px;"></span>
    </div>
    <div class="list-area" id="request-list" style="padding-top: 12px;"></div>
  </div>

</div>

<script>
  let userId = sessionStorage.getItem('jaechung_uid');
  let userName = sessionStorage.getItem('jaechung_uname');
  let currentRoomId = null;
  let renderedMsgCount = 0;

  async function api(path, body = {}) {
    body.user_id = userId;
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    return await res.json();
  }

  function showScreen(name) {
    document.querySelectorAll('.screen').forEach(el => el.classList.remove('active'));
    document.getElementById('screen-' + name).classList.add('active');
  }

  async function initUser() {
    const data = await api('/api/init', { user_name: userName });
    userId = data.user_id;
    userName = data.user_name;
    sessionStorage.setItem('jaechung_uid', userId);
    sessionStorage.setItem('jaechung_uname', userName);
    document.getElementById('my-profile').innerText = `내 닉네임: ${userName}`;
    document.getElementById('online-count').innerText = `🟢 현재 접속 중: ${data.online_count}명`;
  }

  async function startRandomChat() {
    showScreen('chat');
    currentRoomId = null;
    renderedMsgCount = 0;
    document.getElementById('chat-box').innerHTML = '<div class="msg-system">[ 새로운 재충이를 찾는 중입니다... ]</div>';
    document.getElementById('chat-status').innerText = '매칭 대기 중...';
    await api('/api/find_chat');
  }

  async function leaveChat() {
    await api('/api/leave_chat');
    currentRoomId = null;
    showScreen('home');
  }

  async function sendMessage() {
    const input = document.getElementById('chat-input');
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    await api('/api/send_chat', { text });
    pollState();
  }

  function openBoard() {
    showScreen('board');
    loadBoard();
  }

  async function submitPost() {
    const el = document.getElementById('post-content');
    const content = el.value.trim();
    if (!content) return alert('내용을 입력해주세요.');
    el.value = '';
    await api('/api/create_post', { content });
    loadBoard();
  }

  async function loadBoard() {
    const data = await api('/api/get_board');
    const list = document.getElementById('board-list');
    list.innerHTML = '';
    if (data.posts.length === 0) {
      list.innerHTML = '<div class="msg-system" style="margin-top:40px;">등록된 글이 없습니다. 첫 글을 남겨보세요!</div>';
      return;
    }
    data.posts.forEach(p => {
      const isMine = (p.author_id === userId);
      const card = document.createElement('div');
      card.className = 'card';
      card.innerHTML = `
        <div class="card-top">
          <span class="author">${p.author_name} ${isMine ? '(나)' : ''}</span>
          ${!isMine ? `<button class="btn-req" onclick="requestChat('${p.author_id}', '${p.content.slice(0,18).replace(/'/g, "")}')">채팅 요청하기</button>` : ''}
        </div>
        <div class="content">${p.content}</div>
      `;
      list.appendChild(card);
    });
  }

  async function requestChat(targetId, snippet) {
    const res = await api('/api/send_request', { target_id: targetId, post_snippet: snippet });
    alert(res.message);
  }

  function openRequests() {
    showScreen('request');
    loadRequests();
  }

  async function loadRequests() {
    const data = await api('/api/get_requests');
    renderRequests(data.requests);
  }

  function renderRequests(reqs) {
    document.getElementById('btn-req-home').innerText = `💌 요청함 (${reqs.length})`;
    const list = document.getElementById('request-list');
    list.innerHTML = '';
    if (reqs.length === 0) {
      list.innerHTML = '<div class="msg-system" style="margin-top:40px;">도착한 채팅 요청이 없습니다.</div>';
      return;
    }
    reqs.forEach(r => {
      const card = document.createElement('div');
      card.className = 'card';
      card.style.display = 'flex';
      card.style.justifyContent = 'space-between';
      card.style.alignItems = 'center';
      card.innerHTML = `
        <div>
          <div style="font-weight:bold; font-size:14px;">🔔 [${r.from_name}]님의 채팅 요청</div>
          <div style="font-size:12px; color:#546E7A; margin-top:4px;">내 글: "${r.post_snippet}..."</div>
        </div>
        <button class="btn-req" style="padding:8px 14px;" onclick="acceptRequest('${r.req_id}', '${r.from_id}')">채팅하기</button>
      `;
      list.appendChild(card);
    });
  }

  async function acceptRequest(reqId, fromId) {
    const res = await api('/api/accept_request', { req_id: reqId, from_id: fromId });
    if (res.ok) {
      showScreen('chat');
      pollState();
    } else {
      alert(res.message);
      loadRequests();
    }
  }

  async function pollState() {
    if (!userId) return;
    const state = await api('/api/poll');
    document.getElementById('online-count').innerText = `🟢 현재 접속 중: ${state.online_count}명`;
    document.getElementById('btn-req-home').innerText = `💌 요청함 (${state.requests.length})`;

    if (document.getElementById('screen-request').classList.contains('active')) {
      renderRequests(state.requests);
    }

    if (state.room_id && state.room_id !== currentRoomId) {
      currentRoomId = state.room_id;
      renderedMsgCount = 0;
      document.getElementById('chat-box').innerHTML = '';
      showScreen('chat');
    }

    if (state.room_id) {
      document.getElementById('chat-status').innerText = state.partner_name ? `상대: ${state.partner_name}` : '상대방 퇴장';
      const box = document.getElementById('chat-box');
      if (state.messages.length > renderedMsgCount) {
        for (let i = renderedMsgCount; i < state.messages.length; i++) {
          const m = state.messages[i];
          const div = document.createElement('div');
          if (m.system) {
            div.className = 'msg-system';
            div.innerText = `[ ${m.text} ]`;
          } else if (m.sender_id === userId) {
            div.className = 'msg-me';
            div.innerText = m.text;
          } else {
            div.className = 'msg-partner';
            div.innerHTML = `<div class="msg-sender">${m.sender_name}</div>${m.text}`;
          }
          box.appendChild(div);
        }
        renderedMsgCount = state.messages.length;
        box.scrollTop = box.scrollHeight;
      }
    }
  }

  initUser().then(() => {
    setInterval(pollState, 1000);
  });
</script>
</body>
</html>
"""

def get_online_count():
    now = time.time()
    # 최근 5초 이내에 활동 신호(poll)가 온 활성 사용자 수 계산
    return sum(1 for u in users.values() if now - u.get('last_seen', 0) <= 5.0)

def leave_current_room(uid):
    if uid in waiting_queue:
        waiting_queue.remove(uid)
    rid = user_room.pop(uid, None)
    if rid and rid in chat_rooms:
        uname = users.get(uid, {}).get('name', '상대방')
        chat_rooms[rid].append({'system': True, 'text': f'{uname}님이 대화를 종료했습니다.'})
    if uid in users:
        pid = users[uid].get('partner')
        users[uid]['partner'] = None
        if pid and pid in users:
            users[pid]['partner'] = None

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/init', methods=['POST'])
def api_init():
    data = request.json
    uid = data.get('user_id') or str(uuid.uuid4())[:8]
    uname = data.get('user_name') or f"재충이_{uid[:4]}"
    with lock:
        if uid not in users:
            users[uid] = {'name': uname, 'partner': None, 'last_seen': time.time()}
        else:
            users[uid]['last_seen'] = time.time()
        requests_box.setdefault(uid, [])
        online_cnt = get_online_count()
    return jsonify({'user_id': uid, 'user_name': users[uid]['name'], 'online_count': online_cnt})

@app.route('/api/find_chat', methods=['POST'])
def api_find_chat():
    uid = request.json['user_id']
    with lock:
        leave_current_room(uid)
        partner_id = None
        now = time.time()
        while waiting_queue:
            cand = waiting_queue.pop(0)
            # 현재 실제로 접속(최근 5초 이내 활동) 중인 대기자와만 매칭
            if cand != uid and cand in users and users[cand]['partner'] is None and (now - users[cand].get('last_seen', 0) <= 5.0):
                partner_id = cand
                break
        if partner_id:
            rid = str(uuid.uuid4())[:8]
            users[uid]['partner'] = partner_id
            users[partner_id]['partner'] = uid
            user_room[uid] = rid
            user_room[partner_id] = rid
            chat_rooms[rid] = [{
                'system': True,
                'text': f"{users[uid]['name']}님과 {users[partner_id]['name']}님이 연결되었습니다!"
            }]
        else:
            waiting_queue.append(uid)
    return jsonify({'ok': True})

@app.route('/api/leave_chat', methods=['POST'])
def api_leave_chat():
    uid = request.json['user_id']
    with lock:
        leave_current_room(uid)
    return jsonify({'ok': True})

@app.route('/api/send_chat', methods=['POST'])
def api_send_chat():
    data = request.json
    uid = data['user_id']
    text = data.get('text', '').strip()
    with lock:
        rid = user_room.get(uid)
        if rid and rid in chat_rooms and text:
            chat_rooms[rid].append({
                'system': False,
                'sender_id': uid,
                'sender_name': users[uid]['name'],
                'text': text
            })
    return jsonify({'ok': True})

@app.route('/api/create_post', methods=['POST'])
def api_create_post():
    data = request.json
    uid = data['user_id']
    content = data.get('content', '').strip()
    with lock:
        if content and uid in users:
            posts.insert(0, {
                'id': str(uuid.uuid4())[:8],
                'author_id': uid,
                'author_name': users[uid]['name'],
                'content': content
            })
    return jsonify({'ok': True})

@app.route('/api/get_board', methods=['POST'])
def api_get_board():
    with lock:
        return jsonify({'posts': list(posts)})

@app.route('/api/send_request', methods=['POST'])
def api_send_request():
    data = request.json
    uid = data['user_id']
    tid = data['target_id']
    snippet = data.get('post_snippet', '')
    with lock:
        if tid == uid:
            return jsonify({'message': '본인 글에는 요청할 수 없습니다.'})
        if tid not in users:
            return jsonify({'message': '작성자를 찾을 수 없습니다.'})
        requests_box.setdefault(tid, []).append({
            'req_id': str(uuid.uuid4())[:8],
            'from_id': uid,
            'from_name': users[uid]['name'],
            'post_snippet': snippet
        })
    return jsonify({'message': '채팅 요청을 보냈습니다!'})

@app.route('/api/get_requests', methods=['POST'])
def api_get_requests():
    uid = request.json['user_id']
    with lock:
        return jsonify({'requests': list(requests_box.get(uid, []))})

@app.route('/api/accept_request', methods=['POST'])
def api_accept_request():
    data = request.json
    uid = data['user_id']
    req_id = data['req_id']
    from_id = data['from_id']
    with lock:
        requests_box[uid] = [r for r in requests_box.get(uid, []) if r['req_id'] != req_id]
        if from_id not in users:
            return jsonify({'ok': False, 'message': '상대방이 오프라인입니다.'})
        leave_current_room(uid)
        leave_current_room(from_id)

        rid = str(uuid.uuid4())[:8]
        users[uid]['partner'] = from_id
        users[from_id]['partner'] = uid
        user_room[uid] = rid
        user_room[from_id] = rid
        chat_rooms[rid] = [{
            'system': True,
            'text': f"채팅 요청이 수락되어 {users[uid]['name']}님과 {users[from_id]['name']}님의 대화가 시작되었습니다!"
        }]
    return jsonify({'ok': True})

@app.route('/api/poll', methods=['POST'])
def api_poll():
    uid = request.json['user_id']
    with lock:
        if uid in users:
            users[uid]['last_seen'] = time.time()
        rid = user_room.get(uid)
        pid = users.get(uid, {}).get('partner')
        pname = users.get(pid, {}).get('name') if pid else None
        msgs = list(chat_rooms.get(rid, [])) if rid else []
        reqs = list(requests_box.get(uid, []))
        online_cnt = get_online_count()
    return jsonify({
        'room_id': rid,
        'partner_name': pname,
        'messages': msgs,
        'requests': reqs,
        'online_count': online_cnt
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
