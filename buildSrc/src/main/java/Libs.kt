@file:Suppress("unused")

object Libs {
    const val kotlin = "org.jetbrains.kotlin:kotlin-stdlib-jdk7:${Versions.kotlin}"
    const val blueprint = "dev.jahir:Blueprint:${Versions.blueprint}@aar"
    const val junit = "junit:junit:4.13.2"

    // Instrumented tests (app/src/androidTest)
    const val testRunner = "androidx.test:runner:1.7.0"
    const val testExtJunit = "androidx.test.ext:junit:1.3.0"
    const val uiAutomator = "androidx.test.uiautomator:uiautomator:2.4.1"
}
