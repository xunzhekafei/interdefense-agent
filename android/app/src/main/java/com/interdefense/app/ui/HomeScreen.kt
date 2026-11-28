package com.interdefense.app.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.interdefense.app.AppController

// 系统文件选择器能识别的讲稿格式；octet-stream 兜底一些只报通用类型的文件管理器
private val INTERVIEW_ROLES = listOf(
    "AI / ML 工程师",
    "前端工程师",
    "后端工程师",
    "Android 工程师",
    "DevOps 工程师",
    "数据工程师",
    "产品经理",
)

private val SCRIPT_MIME = arrayOf(
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/markdown",
    "application/octet-stream",
)

@Composable
fun HomeScreen(controller: AppController) {
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri != null) controller.importScript(context, uri)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 20.dp),
    ) {
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Column {
                Text("新的练习", style = MaterialTheme.typography.headlineSmall)
                Text(
                    "答辩按讲稿追问，面试按岗位提问",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Row {
                TextButton(onClick = { controller.openHistory() }) { Text("练习记录") }
                if (controller.authEnabled) {
                    TextButton(onClick = { controller.logout() }) { Text("退出") }
                }
            }
        }

        Spacer(Modifier.height(20.dp))
        Text("练习场景", style = MaterialTheme.typography.labelLarge)
        Spacer(Modifier.height(6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(
                selected = controller.scene == "defense",
                onClick = { controller.scene = "defense" },
                label = { Text("毕业答辩") },
            )
            FilterChip(
                selected = controller.scene == "presentation",
                onClick = { controller.scene = "presentation" },
                label = { Text("课程汇报") },
            )
            FilterChip(
                selected = controller.scene == "interview",
                onClick = { controller.scene = "interview" },
                label = { Text("求职面试") },
            )
        }

        if (controller.scene == "interview") {
            Spacer(Modifier.height(18.dp))
            Text("面试压力", style = MaterialTheme.typography.labelLarge)
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("温和", "标准", "压力").forEach { value ->
                    FilterChip(
                        selected = controller.pressure == value,
                        onClick = { controller.pressure = value },
                        label = { Text(value) },
                    )
                }
            }
            Spacer(Modifier.height(16.dp))
            RoleDropdown(controller)
            Spacer(Modifier.height(10.dp))
            Text(
                "面试不需要讲稿；开始后先做自我介绍。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            Spacer(Modifier.height(18.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text("陈述讲稿", style = MaterialTheme.typography.labelLarge)
                OutlinedButton(
                    onClick = { picker.launch(SCRIPT_MIME) },
                    enabled = !controller.busy,
                ) { Text(if (controller.busy) "处理中…" else "上传讲稿文件") }
            }
            Text(
                "支持 .docx / .pptx / .txt / .md；也可以直接粘贴",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            controller.scriptNote?.let { note ->
                Spacer(Modifier.height(6.dp))
                Text(note, style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.secondary)
            }
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(
                value = controller.script,
                onValueChange = { if (it.length <= 20000) controller.script = it },
                modifier = Modifier.fillMaxWidth().height(240.dp),
                placeholder = { Text("粘贴讲稿正文。可以带「研究背景 / 研究方法 / 结果 / 创新 / 局限」小标题。") },
                supportingText = { Text("${controller.script.length} / 20000 字") },
            )
        }

        Spacer(Modifier.height(16.dp))
        Text(
            if (controller.scene == "interview") "面试轮数" else "练习轮数",
            style = MaterialTheme.typography.labelLarge,
        )
        Spacer(Modifier.height(6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(10, 15, 20).forEach { value ->
                FilterChip(
                    selected = controller.rounds == value,
                    onClick = { controller.rounds = value },
                    label = { Text("$value 轮") },
                )
            }
        }

        controller.error?.let { message ->
            Spacer(Modifier.height(12.dp))
            Text(message, color = MaterialTheme.colorScheme.error,
                style = MaterialTheme.typography.bodySmall)
        }

        Spacer(Modifier.height(20.dp))
        Button(
            onClick = { controller.startSession() },
            enabled = !controller.busy,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(
                when {
                    controller.busy -> "请稍候…"
                    controller.scene == "interview" -> "开始面试"
                    else -> "生成摘要卡"
                },
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "结束后在手机上查看总分和维度分；逐题复盘、单元覆盖等完整报告在电脑端打开同一场即可。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}


@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RoleDropdown(controller: AppController) {
    var expanded by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(
        expanded = expanded,
        onExpandedChange = { expanded = it },
        modifier = Modifier.fillMaxWidth(),
    ) {
        OutlinedTextField(
            value = controller.role,
            onValueChange = {},
            readOnly = true,
            label = { Text("面试岗位") },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = expanded) },
            modifier = Modifier
                .fillMaxWidth()
                .menuAnchor(MenuAnchorType.PrimaryNotEditable),
        )
        ExposedDropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false },
        ) {
            INTERVIEW_ROLES.forEach { role ->
                DropdownMenuItem(
                    text = { Text(role) },
                    onClick = {
                        controller.role = role
                        expanded = false
                    },
                )
            }
        }
    }
}
