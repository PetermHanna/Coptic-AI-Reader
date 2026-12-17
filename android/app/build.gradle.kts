plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "org.copticreader.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.copticreader.app"
        minSdk = 26
        targetSdk = 35
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "0.1." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    // One app per phone type, so each carries only its own copy of the AI runtime
    // (36 MB for 64-bit phones, 26 MB for old 32-bit ones) instead of both.
    splits {
        abi {
            isEnable = true
            reset()
            include("arm64-v8a", "armeabi-v7a")
            isUniversalApk = false
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // signed with the debug key so it installs directly (no Play Store)
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    // the AI model is stored uncompressed, so the phone can read it in place
    androidResources { noCompress += listOf("ort") }

    sourceSets["main"].assets.srcDirs(layout.buildDirectory.dir("generated/www-assets"))
}

// Bundle the app screen (the same files as the web version), the books and the model.
val copyWebAssets by tasks.registering(Sync::class) {
    val root = rootProject.projectDir.parentFile
    from(root) {
        include("index.html", "src/**", "fonts/**", "books/**", "icons/**")
        into("www")
    }
    from(rootProject.file("model")) {
        include("zipa_small_ns.ort", "tokens.txt")
        into("model")
    }
    into(layout.buildDirectory.dir("generated/www-assets"))
}
tasks.named("preBuild") { dependsOn(copyWebAssets) }

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    implementation("androidx.webkit:webkit:1.12.1")
    testImplementation("junit:junit:4.13.2")
}
