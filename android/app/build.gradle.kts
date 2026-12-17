// Version code comes from the GitHub Actions run number, so every build on main is newer.
val buildNumber = (System.getenv("VERSION_CODE") ?: "1").toInt()
// The release key lives encrypted in the repo; CI decrypts it to KEYSTORE_FILE.
val keystoreFile = System.getenv("KEYSTORE_FILE")?.let { file(it) }

plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "io.github.dragaba7.chesslab"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.dragaba7.chesslab"
        minSdk = 26
        targetSdk = 36
        versionCode = buildNumber
        versionName = "1.$buildNumber"
        ndk { abiFilters += listOf("arm64-v8a") }
        buildConfigField("String", "UPDATE_REPO", "\"Dragaba7/chesslab\"")
    }

    buildFeatures { buildConfig = true }

    signingConfigs {
        if (keystoreFile != null) {
            create("release") {
                storeFile = keystoreFile
                storePassword = System.getenv("KEYSTORE_PASSWORD")
                keyAlias = "chesslab"
                keyPassword = System.getenv("KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
        }
    }

    // Stockfish ships as lib/arm64-v8a/libstockfish.so so Android installs it as an executable file.
    packaging { jniLibs { useLegacyPackaging = true } }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

chaquopy {
    defaultConfig {
        version = "3.13"
        // The board server reads its web files from disk.
        extractPackages("webapp")
    }
}
