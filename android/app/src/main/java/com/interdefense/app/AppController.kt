package com.interdefense.app

import android.content.ContentResolver
import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.interdefense.app.data.Api
import com.interdefense.app.data.ApiException
import com.interdefense.app.data.ChatMessage
import com.interdefense.app.data.DimensionRow
import com.interdefense.app.data.HistoryItem
import com.interdefense.app.data.Prefs
import com.interdefense.app.data.SessionSocket
import com.interdefense.app.data.SummaryRow
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

enum class Screen { Login, Home, Summary, Chat, Report, History }

/**
 * 整个练习流程的状态机：登录 → 首页 → 摘要卡 → 对话 → 报告。
 *
 * 没有引入 ViewModel / DI：三个屏幕共享同一份状态，一个持有 Compose
 * mutableStateOf 的类足够了。网络调用全部在 IO 线程，结果回到主线程再写状态。
 */
class AppController(context: Context) {

    private val prefs = Prefs(context.applicationContext)
    private val main = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var socket: SessionSocket? = null

    var screen by mutableStateOf(Screen.Home)
        private set
    var baseUrl by mutableStateOf(prefs.baseUrl)
    var username by mutableStateOf("")
    var password by mutableStateOf("")
    var authEnabled by mutableStateOf(false)
    var loggedIn by mutableStateOf(false)
    var checking by mutableStateOf(true)
    var busy by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)

    // 首页输入
    var scene by mutableStateOf("defense")
    var script by mutableStateOf("")
    var rounds by mutableStateOf(15)
    var pressure by mutableStateOf("标准")
    /** 求职面试的岗位；答辩/汇报不使用 */
    var role by mutableStateOf("AI / ML 工程师")
    var history by mutableStateOf<List<HistoryItem>>(emptyList())
    /** 文件导入的结果提示（成功字数或失败原因） */
    var scriptNote by mutableStateOf<String?>(null)
    /** 上传的文件名（去扩展名），用作场次标题 */
    var scriptTitle by mutableStateOf<String?>(null)

    // 当前场次
    var sessionId by mutableStateOf<String?>(null)
        private set
    var messages by mutableStateOf<List<ChatMessage>>(emptyList())
    var connected by mutableStateOf(false)
    var streaming by mutableStateOf(false)
    var transcribing by mutableStateOf(false)
    var summaryRows by mutableStateOf<List<SummaryRow>>(emptyList())

    // 报告
    var overall by mutableStateOf<Double?>(null)
    var dimensions by mutableStateOf<List<DimensionRow>>(emptyList())
    var reportSummary by mutableStateOf("")

    init {
        bootstrap()
    }

    private fun bootstrap() {
        checking = true
        scope.launch {
            try {
                val me = withContext(Dispatchers.IO) { Api.me(prefs.baseUrl, prefs.token) }
                authEnabled = me.optBoolean("enabled", false)
                loggedIn = !authEnabled || me.optString("user").isNotBlank()
                screen = if (loggedIn) Screen.Home else Screen.Login
            } catch (reason: Exception) {
                // 连不上后端：停在登录页，地址可以改，方便局域网第一次配置
                authEnabled = true
                screen = Screen.Login
                // 401 只表示 token 过期，不用吓用户；网络错误才把原因显示出来
                error = if (reason is ApiException && reason.code == 401) null else reason.message
            } finally {
                checking = false
            }
        }
    }

    fun retryConnection() {
        error = null
        prefs.baseUrl = baseUrl
        bootstrap()
    }

    fun login() {
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                prefs.baseUrl = baseUrl
                val result = withContext(Dispatchers.IO) {
                    Api.login(prefs.baseUrl, username.trim(), password)
                }
                prefs.token = result.optString("token").takeIf { it.isNotBlank() }
                loggedIn = true
                password = ""
                screen = Screen.Home
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    fun logout() {
        socket?.close()
        socket = null
        prefs.token = null
        loggedIn = false
        screen = Screen.Login
    }

    // ---- 首页 → 摘要卡 ----

    fun startSession() {
        if (busy) return
        // 求职面试不需要讲稿；答辩/汇报必须有陈述内容
        if (scene != "interview" && script.trim().length < 50) {
            error = "讲稿太短了：至少粘贴一段正文（50 字以上）"
            return
        }
        busy = true
        error = null
        scope.launch {
            try {
                prefs.baseUrl = baseUrl
                val body = if (scene == "interview") "" else script.trim()
                val created = withContext(Dispatchers.IO) {
                    Api.createSession(
                        prefs.baseUrl, prefs.token, scene, body, rounds, pressure,
                        role = if (scene == "interview") role else (scriptTitle ?: "答辩"),
                    )
                }
                val id = created.optString("id")
                sessionId = id
                if (scene == "interview") {
                    // 面试没有陈述单元，不需要摘要卡，直接开始
                    openChat(id)
                    return@launch
                }
                val card = withContext(Dispatchers.IO) {
                    Api.summaryCard(prefs.baseUrl, prefs.token, id)
                }.optJSONObject("summary_card")
                summaryRows = parseSummary(card)
                screen = Screen.Summary
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    /** 从系统文件选择器导入讲稿；解析在服务端完成。 */
    fun importScript(context: Context, uri: Uri) {
        if (busy) return
        busy = true
        error = null
        scriptNote = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) { readAndUpload(context, uri) }
                val text = result.optString("text")
                if (text.isBlank()) throw IllegalStateException("文件里没有提取到文字")
                script = text
                scriptTitle = result.optString("filename")
                    .substringBeforeLast('.').trim().take(120).ifBlank { null }
                val chars = result.optInt("chars", text.length)
                val truncated = result.optBoolean("truncated")
                scriptNote = "已导入 $chars 字" + if (truncated) "（超出 2 万字，已截断）" else ""
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    private fun readAndUpload(context: Context, uri: Uri): JSONObject {
        val resolver = context.contentResolver
        val name = displayName(resolver, uri) ?: "讲稿"
        val bytes = resolver.openInputStream(uri)?.use { it.readBytes() }
            ?: throw IllegalStateException("无法读取这个文件")
        if (bytes.size > 10 * 1024 * 1024) {
            throw IllegalArgumentException("文件超过 10 MB，请只上传讲稿正文")
        }
        return Api.importScript(prefs.baseUrl, prefs.token, name, bytes)
    }

    private fun displayName(resolver: ContentResolver, uri: Uri): String? {
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) return cursor.getString(0)
        }
        return null
    }

    private fun parseSummary(card: JSONObject?): List<SummaryRow> {
        val claims = card?.optJSONArray("claims") ?: JSONArray()
        val rows = ArrayList<SummaryRow>(claims.length())
        for (index in 0 until claims.length()) {
            val item = claims.optJSONObject(index) ?: continue
            rows.add(SummaryRow(item.optString("unit_ref"), item.optString("text")))
        }
        return rows
    }

    fun confirmSummary() {
        val id = sessionId ?: return
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                withContext(Dispatchers.IO) { Api.confirmSummary(prefs.baseUrl, prefs.token, id) }
                openChat(id)
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    fun abandonSession() {
        socket?.close()
        socket = null
        sessionId = null
        summaryRows = emptyList()
        script = ""
        scriptNote = null
        scriptTitle = null
        screen = Screen.Home
    }

    // ---- 对话 ----

    private fun openChat(id: String, sendStart: Boolean = true) {
        if (sendStart) messages = emptyList()
        connected = false
        streaming = false
        error = null
        socket = SessionSocket(
            base = prefs.baseUrl,
            token = prefs.token,
            sessionId = id,
            onSnapshot = { data -> main.post { applySnapshot(data) } },
            onDelta = { text -> main.post { appendDelta(text) } },
            onClosed = { reason ->
                main.post {
                    connected = false
                    if (screen == Screen.Chat && reason.isNotBlank()) error = reason
                }
            },
        ).also { it.connect() }
        screen = Screen.Chat
        // 新场次才需要发 start；从历史恢复时以快照里的消息为准
        if (sendStart) socket?.send("start")
    }

    private fun parseMessages(data: JSONObject): List<ChatMessage> {
        val array = data.optJSONArray("messages") ?: JSONArray()
        val list = ArrayList<ChatMessage>(array.length())
        for (index in 0 until array.length()) {
            val item = array.optJSONObject(index) ?: continue
            list.add(
                ChatMessage(
                    id = item.optString("id"),
                    role = item.optString("role"),
                    text = item.optString("text"),
                    status = item.optString("status"),
                ),
            )
        }
        return list
    }

    private fun applySnapshot(data: JSONObject) {
        connected = true
        val list = parseMessages(data)
        messages = list
        streaming = !data.isNull("active_turn") && data.optString("active_turn").isNotBlank()
        // 后端失败（例如一题没答就结束）会把原因写进 error；客户端必须据此退出等待，
        // 否则「正在生成报告」会一直转，直到轮询超时。
        val failure = data.optString("error")
        if (failure.isNotBlank()) {
            error = failure
            busy = false
            streaming = false
            transcribing = false
        }
        val report = data.optJSONObject("report")
        if (report != null && data.optString("status") == "completed") {
            applyReport(report)
            screen = Screen.Report
        }
    }

    private fun appendDelta(text: String) {
        if (text.isEmpty()) return
        val list = messages.toMutableList()
        val last = list.lastOrNull()
        if (last != null && last.role == "assistant" && last.status == "streaming") {
            list[list.lastIndex] = last.copy(text = last.text + text)
        } else {
            list.add(ChatMessage("local-${System.nanoTime()}", "assistant", text, "streaming"))
        }
        messages = list
        streaming = true
    }

    fun sendAnswer(text: String) {
        val body = text.trim()
        if (body.isEmpty() || streaming) return
        val sent = socket?.send("answer", body) ?: false
        if (!sent) {
            error = "连接还没就绪，请稍后重试"
            return
        }
        error = null
        messages = messages + ChatMessage("local-${System.nanoTime()}", "user", body, "streaming")
        streaming = true
    }

    fun finishSession() {
        val id = sessionId ?: return
        if (busy) return
        val answered = messages.count { it.role == "user" && it.status == "completed" }
        if (answered == 0) {
            error = "还没有回答任何问题，先答一题再结束"
            return
        }
        socket?.send("finish")
        busy = true
        error = null
        scope.launch {
            repeat(150) {                     // 最多等 5 分钟：长报告要逐题评分
                delay(2000)
                val data = runCatching {
                    withContext(Dispatchers.IO) { Api.session(prefs.baseUrl, prefs.token, id) }
                }.getOrNull()
                val failure = data?.optString("error").orEmpty()
                if (failure.isNotBlank()) {
                    busy = false
                    error = failure
                    return@launch
                }
                val report = data?.optJSONObject("report")
                if (report != null) {
                    applyReport(report)
                    screen = Screen.Report
                    busy = false
                    return@launch
                }
            }
            busy = false
            error = "报告生成超时，可以稍后在电脑端打开这一场查看"
        }
    }

    private fun applyReport(report: JSONObject) {
        overall = if (report.isNull("overall")) null else report.optDouble("overall").takeIf { !it.isNaN() }
        reportSummary = report.optString("summary")
        val scores = report.optJSONObject("dimension_scores") ?: JSONObject()
        dimensions = scores.keys().asSequence()
            .map { DimensionRow(it, scores.optDouble(it, 0.0)) }
            .toList()
    }

    fun openHistory() {
        screen = Screen.History
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                val array = withContext(Dispatchers.IO) {
                    Api.sessions(prefs.baseUrl, prefs.token)
                }
                history = (0 until array.length()).mapNotNull { index ->
                    val item = array.optJSONObject(index) ?: return@mapNotNull null
                    HistoryItem(
                        id = item.optString("id"),
                        role = item.optString("role"),
                        candidate = item.optString("candidate"),
                        createdAt = item.optString("created_at"),
                        status = item.optString("status"),
                        scene = item.optString("scene"),
                    )
                }
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    /** 打开一条历史：有报告看报告，没完成就接着聊（不重发 start）。 */
    fun openHistoryItem(item: HistoryItem) {
        if (busy) return
        busy = true
        error = null
        scope.launch {
            try {
                val data = withContext(Dispatchers.IO) {
                    Api.session(prefs.baseUrl, prefs.token, item.id)
                }
                sessionId = item.id
                val loadedScene = data.optString("scene")
                if (loadedScene.isNotBlank()) scene = loadedScene
                messages = parseMessages(data)
                val report = data.optJSONObject("report")
                if (report != null) {
                    applyReport(report)
                    screen = Screen.Report
                } else {
                    openChat(item.id, sendStart = false)
                }
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                busy = false
            }
        }
    }

    /** 删除一条练习记录；删掉的正是当前打开的场次时，一并清空本地状态。 */
    fun deleteHistoryItem(item: HistoryItem) {
        scope.launch {
            try {
                withContext(Dispatchers.IO) {
                    Api.deleteSession(prefs.baseUrl, prefs.token, item.id)
                }
                history = history.filterNot { it.id == item.id }
                if (sessionId == item.id) {
                    sessionId = null
                    messages = emptyList()
                    socket?.close()
                    socket = null
                }
            } catch (reason: Exception) {
                error = reason.message
            }
        }
    }

    /** 录音上传服务端转写；成功后交回界面填进输入框。 */
    fun transcribeAudio(bytes: ByteArray, mimeType: String, onText: (String) -> Unit) {
        val id = sessionId ?: return
        if (transcribing) return
        transcribing = true
        error = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    Api.transcribe(prefs.baseUrl, prefs.token, id, bytes, mimeType)
                }
                val text = result.optString("text").trim()
                if (text.isBlank()) error = "没有听清，请重试" else onText(text)
            } catch (reason: Exception) {
                error = reason.message
            } finally {
                transcribing = false
            }
        }
    }

    fun backHome() {
        socket?.close()
        socket = null
        sessionId = null
        messages = emptyList()
        dimensions = emptyList()
        overall = null
        reportSummary = ""
        summaryRows = emptyList()
        transcribing = false
        history = emptyList()
        screen = Screen.Home
    }

    fun clearError() {
        error = null
    }

    /** 界面销毁（旋转、退出）时释放连接，避免后台继续收 WebSocket。 */
    fun dispose() {
        socket?.close()
        socket = null
        scope.cancel()
    }
}
