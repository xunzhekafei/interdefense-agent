package com.interdefense.app.ui

import android.Manifest
import android.content.pm.PackageManager
import android.media.MediaRecorder
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.interdefense.app.AppController
import com.interdefense.app.data.ChatMessage
import java.io.File

@Composable
fun ChatScreen(controller: AppController) {
    val context = LocalContext.current
    var draft by remember { mutableStateOf("") }
    var recording by remember { mutableStateOf(false) }
    var recorder by remember { mutableStateOf<MediaRecorder?>(null) }
    var audioFile by remember { mutableStateOf<File?>(null) }

    fun startRecording() {
        val file = File.createTempFile("answer-", ".m4a", context.cacheDir)
        val created = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            MediaRecorder(context)
        } else {
            @Suppress("DEPRECATION")
            MediaRecorder()
        }
        try {
            created.apply {
                setAudioSource(MediaRecorder.AudioSource.MIC)
                setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
                setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                setAudioEncodingBitRate(64_000)
                setAudioSamplingRate(16_000)
                setOutputFile(file.absolutePath)
                prepare()
                start()
            }
            recorder = created
            audioFile = file
            recording = true
            controller.error = null
        } catch (reason: Exception) {
            created.release()
            file.delete()
            controller.error = "无法开始录音：${reason.message}"
        }
    }

    fun stopRecording() {
        val active = recorder ?: return
        recorder = null
        recording = false
        try {
            active.stop()
        } catch (_: RuntimeException) {
            // 录得太短时 stop() 会抛，下面按文件大小判断
        }
        active.release()
        val file = audioFile ?: return
        audioFile = null
        if (file.length() < 1024) {
            file.delete()
            controller.error = "录得太短了，再说一次？"
            return
        }
        val bytes = file.readBytes()
        file.delete()
        // 录音交给服务端转写：国产 ROM 未必有系统语音识别服务
        controller.transcribeAudio(bytes, "audio/mp4") { text -> draft = text }
    }

    DisposableEffect(Unit) {
        onDispose {
            recorder?.runCatching { stop() }
            recorder?.release()
            recorder = null
            audioFile?.delete()
        }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) startRecording()
        else controller.error = "需要录音权限才能用语音作答，也可以直接打字"
    }

    fun onMicClick() {
        if (recording) {
            stopRecording()
            return
        }
        val allowed = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (allowed) startRecording() else permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
    }

    val listState = rememberLazyListState()
    val lastText = controller.messages.lastOrNull()?.text
    LaunchedEffect(controller.messages.size, lastText) {
        if (controller.messages.isNotEmpty()) {
            listState.animateScrollToItem(controller.messages.lastIndex)
        }
    }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TextButton(onClick = { controller.backHome() }) { Text("←") }
                Column(Modifier.weight(1f)) {
                    val title = when (controller.scene) {
                        "interview" -> "模拟面试"
                        "presentation" -> "课程汇报"
                        else -> "答辩追问"
                    }
                    Text(
                        if (controller.connected) title else "正在连接…",
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        if (controller.scene == "interview") "一次一题 · 先做自我介绍"
                        else "一次一题 · 答完再继续",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                TextButton(
                    onClick = { controller.finishSession() },
                    enabled = !controller.busy,
                ) { Text("结束并出报告") }
            }

            LazyColumn(
                state = listState,
                modifier = Modifier.weight(1f).fillMaxWidth(),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                items(controller.messages) { message -> MessageBubble(message) }
            }

            controller.error?.let { message ->
                Text(
                    message,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }

            Column(Modifier.fillMaxWidth().imePadding().padding(16.dp)) {
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = {
                        Text(
                            when {
                                controller.transcribing -> "正在识别录音…"
                                recording -> "正在录音，说完点「停止」"
                                else -> "输入你的回答"
                            },
                        )
                    },
                    minLines = 2,
                    maxLines = 5,
                )
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedButton(
                        onClick = { onMicClick() },
                        enabled = !controller.busy && !controller.transcribing && !controller.streaming,
                    ) {
                        Text(
                            when {
                                controller.transcribing -> "识别中…"
                                recording -> "停止"
                                else -> "录音作答"
                            },
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    Button(
                        onClick = {
                            controller.sendAnswer(draft)
                            draft = ""
                        },
                        enabled = draft.isNotBlank() && !controller.streaming && !controller.transcribing,
                    ) { Text(if (controller.streaming) "等待回复…" else "发送") }
                }
            }
        }

        if (controller.busy) {
            Box(
                Modifier.fillMaxSize().background(Color(0x66000000)),
                contentAlignment = Alignment.Center,
            ) {
                Surface(shape = RoundedCornerShape(12.dp), color = MaterialTheme.colorScheme.surface) {
                    Row(
                        Modifier.padding(horizontal = 22.dp, vertical = 18.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(12.dp))
                        Text("正在生成报告…")
                    }
                }
            }
        }
    }
}

@Composable
private fun MessageBubble(message: ChatMessage) {
    val isUser = message.role == "user"
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (isUser) Arrangement.End else Arrangement.Start,
    ) {
        Surface(
            color = if (isUser) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface,
            contentColor = if (isUser) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier.widthIn(max = 320.dp),
        ) {
            Text(
                message.text.ifBlank { "…" },
                modifier = Modifier.padding(12.dp),
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}
