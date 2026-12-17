package io.github.dragaba7.chesslab;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/** Starts the Python board server and its Stockfish engines, then shows the board full screen. */
public class MainActivity extends Activity {
    private static final String TAG = "ChessLab";
    private static final String PAGE =
            "<html><body style='margin:0;background:#0d110f;color:#9aa798;font-family:sans-serif;"
            + "display:flex;height:100vh;align-items:center;justify-content:center;flex-direction:column'>"
            + "<div style='font-size:64px'>&#9822;</div><p>%s</p></body></html>";

    private WebView web;
    private boolean boardLoaded;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(0xFF0D110F);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                if ("127.0.0.1".equals(url.getHost())) return false;
                startActivity(new Intent(Intent.ACTION_VIEW, url));  // external links open in the browser
                return true;
            }
        });
        setContentView(web);
        showMessage("Starting the engines\u2026");
        startBoard();
        UpdateChecker.check(this);
    }

    private void startBoard() {
        new Thread(() -> {
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                String stockfish = getApplicationInfo().nativeLibraryDir + "/libstockfish.so";
                int port = Python.getInstance().getModule("chesslab_android")
                        .callAttr("start", stockfish).toInt();
                runOnUiThread(() -> {
                    boardLoaded = true;
                    web.loadUrl("http://127.0.0.1:" + port + "/");
                });
            } catch (Throwable error) {
                Log.e(TAG, "Chess Lab could not start", error);
                runOnUiThread(() -> showMessage("Chess Lab could not start: "
                        + android.text.Html.escapeHtml(String.valueOf(error.getMessage()))));
            }
        }, "chesslab-start").start();
    }

    private void showMessage(String text) {
        web.loadDataWithBaseURL(null, String.format(PAGE, text), "text/html", "utf-8", null);
    }

    @Override
    public void onBackPressed() {
        if (boardLoaded && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
