package com.sysadmindoc.iosicons

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import java.util.Locale

class LauncherApplyActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        route(intent)
        finish()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        route(intent)
        finish()
    }

    private fun route(sourceIntent: Intent?) {
        val slug = sourceIntent?.data?.lastPathSegment?.lowercase(Locale.US)
        val target = LauncherIntents.TARGETS[slug]
        if (target == null) {
            copyDiagnostics(
                ApplyFailureDiagnostic(
                    slug = slug ?: "missing",
                    targetLabel = "Unknown launcher",
                    targetPackage = "unknown",
                    resolvedFallback = "none",
                    failure = "unknown launcher shortcut",
                    applyIntentSummary = "none",
                ),
            )
            Toast.makeText(this, R.string.launcher_apply_unknown_report, Toast.LENGTH_SHORT).show()
            return
        }

        target.noticeResId?.let { message ->
            Toast.makeText(this, message, Toast.LENGTH_LONG).show()
        }

        val spec = target.apply(packageName) { pkg -> packageManager.getLaunchIntentForPackage(pkg) != null }
        val applyIntent = spec.resolve(packageManager::getLaunchIntentForPackage)
        if (applyIntent == null) {
            handleApplyFailure(slug, target, spec.diagnosticSummary(), "not installed")
            return
        }
        try {
            startActivity(applyIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (error: ActivityNotFoundException) {
            handleApplyFailure(slug, target, applyIntent.diagnosticSummary(), error::class.java.simpleName)
        } catch (error: SecurityException) {
            handleApplyFailure(slug, target, applyIntent.diagnosticSummary(), error::class.java.simpleName)
        }
    }

    private fun handleApplyFailure(
        slug: String?,
        target: LauncherTarget,
        applyIntentSummary: String,
        failure: String,
    ) {
        copyDiagnostics(
            ApplyFailureDiagnostic(
                slug = slug ?: "missing",
                targetLabel = target.label,
                targetPackage = target.targetPackage,
                resolvedFallback = target.fallbackDescription(),
                failure = failure,
                applyIntentSummary = applyIntentSummary,
            ),
        )
        openFallback(target, copiedDiagnostics = true)
    }

    private fun openFallback(target: LauncherTarget, copiedDiagnostics: Boolean) {
        Toast.makeText(
            this,
            getString(
                if (copiedDiagnostics) {
                    R.string.launcher_apply_unavailable_report
                } else {
                    R.string.launcher_apply_unavailable
                },
                target.label,
            ),
            Toast.LENGTH_LONG,
        ).show()

        for (fallbackIntent in target.fallbackIntents()) {
            try {
                startActivity(fallbackIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return
            } catch (_: ActivityNotFoundException) {
                continue
            } catch (_: SecurityException) {
                continue
            }
        }
    }

    private fun copyDiagnostics(report: ApplyFailureDiagnostic) {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager ?: return
        clipboard.setPrimaryClip(
            ClipData.newPlainText(
                getString(R.string.launcher_apply_diagnostics_clip_label),
                report.toClipboardText(this),
            ),
        )
    }

    private data class ApplyFailureDiagnostic(
        val slug: String,
        val targetLabel: String,
        val targetPackage: String,
        val resolvedFallback: String,
        val failure: String,
        val applyIntentSummary: String,
    ) {
        fun toClipboardText(context: Context): String = buildString {
            appendLine("iOS Icon Pack launcher apply diagnostics")
            appendLine("App version: ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})")
            appendLine(
                "Android: ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT}); " +
                    "${Build.MANUFACTURER} ${Build.MODEL}",
            )
            appendLine("App package: ${context.packageName}")
            appendLine("Launcher slug: $slug")
            appendLine("Launcher target: $targetLabel")
            appendLine("Target package: $targetPackage")
            appendLine("Resolved fallback: $resolvedFallback")
            appendLine("Failure: $failure")
            appendLine("Apply intent: $applyIntentSummary")
            appendLine("Telemetry: not sent; this report was copied locally from the device.")
        }
    }

    private fun Intent.diagnosticSummary(): String {
        val parts = mutableListOf<String>()
        action?.let { parts += "action=$it" }
        getPackage()?.let { parts += "package=$it" }
        component?.let { parts += "component=${it.flattenToShortString()}" }
        dataString?.let { parts += "data=$it" }
        return parts.ifEmpty { listOf("empty intent") }.joinToString(", ")
    }

    private fun IntentSpec.diagnosticSummary(): String = "launch $packageName"

    private fun LauncherTarget.fallbackDescription(): String = when (val fallback = fallback) {
        is FallbackSpec.Store -> "market://details?id=${fallback.packageName}; " +
            "https://play.google.com/store/apps/details?id=${fallback.packageName}"
        is FallbackSpec.Web -> fallback.url
    }

    private fun LauncherTarget.fallbackIntents(): List<Intent> = when (val fallback = fallback) {
        is FallbackSpec.Store -> listOf(
            Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=${fallback.packageName}")),
            Intent(
                Intent.ACTION_VIEW,
                Uri.parse("https://play.google.com/store/apps/details?id=${fallback.packageName}"),
            ),
        )
        is FallbackSpec.Web -> listOf(Intent(Intent.ACTION_VIEW, Uri.parse(fallback.url)))
    }
}
