package com.okira59.golorananalizi;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

import java.util.LinkedHashMap;
import java.util.Map;

public class MainActivity extends Activity {
    private static final String BASE_URL = "https://okira59.github.io/gol/?app=1";
    private static final String GUVENLI_URL = "https://okira59.github.io/gol/guvenli/?app=1";
    private static final String GUNLUK_URL = "https://okira59.github.io/gol/gunluk/?app=1";

    private static final int BG_DARK = Color.parseColor("#0f172a");
    private static final int BG_DRAWER = Color.parseColor("#0b1220");
    private static final int BG_ACTIVE = Color.parseColor("#1e293b");
    private static final int BORDER = Color.parseColor("#1e293b");
    private static final int TEXT_MAIN = Color.parseColor("#f8fafc");
    private static final int TEXT_MUTED = Color.parseColor("#94a3b8");
    private static final int ACCENT = Color.parseColor("#4ade80");

    private static class NavItem {
        final String key;
        final String label;
        final String externalUrl; // null => main panel tab

        NavItem(String key, String label, String externalUrl) {
            this.key = key;
            this.label = label;
            this.externalUrl = externalUrl;
        }
    }

    private static final NavItem[] MAIN_TABS = new NavItem[] {
        new NavItem("ozet", "Özet", null),
        new NavItem("ust", "Gol Üst (2.5 - 5.5)", null),
        new NavItem("iy", "İlk Yarı Gol", null),
        new NavItem("iyms", "İY/MS 1/2 - 2/1", null),
        new NavItem("skor", "Skorlar", null),
        new NavItem("liste", "Maç Listesi", null),
        new NavItem("kupon", "Kuponlar", null),
        new NavItem("gunlukkupon", "Günlük Kuponlar (2.5-7)", null),
        new NavItem("skorkupon", "Skor Kuponları (İY / MS)", null),
        new NavItem("iykgkupon", "İY KG Var Kuponları", null),
        new NavItem("ara", "Oran Ara", null),
        new NavItem("tutan", "Tutan Oranlar", null),
        new NavItem("gunluk", "Günlük Tutan Oranlar", null),
        new NavItem("surpriz", "İY/MS 1/X-2/X-1/2-2/1 Tutanlar", null),
        new NavItem("sportoto", "Spor Toto Oran Analizi", null),
    };

    private static final NavItem[] EXTRA_PANELS = new NavItem[] {
        new NavItem("ext_guvenli", "Güvenli Kuponlar (2.5-5)", GUVENLI_URL),
        new NavItem("ext_gunluk", "Günlük Kuponlar (Ayrı Panel)", GUNLUK_URL),
    };

    private WebView webView;
    private TextView titleView;
    private View scrimView;
    private LinearLayout drawerPanel;
    private int drawerWidthPx;
    private boolean drawerOpen = false;
    private String currentKey = "ozet";
    private boolean onMainPanel = true;
    private final Map<String, LinearLayout> rowViews = new LinkedHashMap<>();
    private final Map<String, TextView> rowLabels = new LinkedHashMap<>();
    private final Map<String, View> rowIndicators = new LinkedHashMap<>();
    private OnBackInvokedCallback backCallback;
    private String lastFailedUrl = null;

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()
        ));
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        if (savedInstanceState != null) {
            currentKey = savedInstanceState.getString("currentKey", "ozet");
            onMainPanel = savedInstanceState.getBoolean("onMainPanel", true);
        }

        drawerWidthPx = dp(296);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BG_DARK);
        root.setFitsSystemWindows(false);

        root.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override
            public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    Insets bars = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                    );
                    v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                } else {
                    v.setPadding(
                        insets.getSystemWindowInsetLeft(),
                        insets.getSystemWindowInsetTop(),
                        insets.getSystemWindowInsetRight(),
                        insets.getSystemWindowInsetBottom()
                    );
                }
                return insets;
            }
        });

        // Main vertical container: Top bar + WebView
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setBackgroundColor(BG_DARK);

        content.addView(buildTopBar(), new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(54)
        ));

        View topDivider = new View(this);
        topDivider.setBackgroundColor(BORDER);
        content.addView(topDivider, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(1)
        ));

        webView = buildWebView();
        content.addView(webView, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ));

        root.addView(content, new FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ));

        // Scrim behind slide-out drawer
        scrimView = new View(this);
        scrimView.setBackgroundColor(Color.parseColor("#99000000"));
        scrimView.setAlpha(0f);
        scrimView.setVisibility(View.GONE);
        scrimView.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                closeDrawer();
            }
        });
        root.addView(scrimView, new FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ));

        // Left navigation drawer
        drawerPanel = buildDrawer();
        drawerPanel.setTranslationX(-drawerWidthPx);
        drawerPanel.setVisibility(View.GONE);
        FrameLayout.LayoutParams drawerLp = new FrameLayout.LayoutParams(
            drawerWidthPx, ViewGroup.LayoutParams.MATCH_PARENT
        );
        drawerLp.gravity = Gravity.START;
        root.addView(drawerPanel, drawerLp);

        setContentView(root);
        updateActiveHighlight();

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController ctrl = getWindow().getInsetsController();
            if (ctrl != null) {
                ctrl.setSystemBarsAppearance(0,
                    WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            backCallback = new OnBackInvokedCallback() {
                @Override
                public void onBackInvoked() {
                    handleBack();
                }
            };
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, backCallback
            );
        }

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        } else {
            webView.loadUrl(BASE_URL + "#" + currentKey);
        }
    }

    private LinearLayout buildTopBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(BG_DARK);
        bar.setPadding(dp(4), 0, dp(4), 0);

        // Top-left hamburger menu button
        TextView menuBtn = new TextView(this);
        menuBtn.setText("\u2630"); // ☰
        menuBtn.setTextColor(TEXT_MAIN);
        menuBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        menuBtn.setGravity(Gravity.CENTER);
        menuBtn.setContentDescription("Menü");
        menuBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (drawerOpen) closeDrawer();
                else openDrawer();
            }
        });
        bar.addView(menuBtn, new LinearLayout.LayoutParams(dp(48), dp(48)));

        // Title + subtitle
        LinearLayout titleBox = new LinearLayout(this);
        titleBox.setOrientation(LinearLayout.VERTICAL);
        titleBox.setGravity(Gravity.CENTER_VERTICAL);
        titleBox.setPadding(dp(6), 0, dp(6), 0);

        titleView = new TextView(this);
        titleView.setText("Özet");
        titleView.setTextColor(TEXT_MAIN);
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        titleView.setTypeface(Typeface.DEFAULT_BOLD);
        titleView.setSingleLine(true);
        titleView.setEllipsize(TextUtils.TruncateAt.END);
        titleBox.addView(titleView);

        TextView subView = new TextView(this);
        subView.setText("Gol & Oran Analizi");
        subView.setTextColor(TEXT_MUTED);
        subView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        subView.setSingleLine(true);
        titleBox.addView(subView);

        titleBox.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (drawerOpen) closeDrawer();
                else openDrawer();
            }
        });
        bar.addView(titleBox, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));

        // Top-right refresh button
        TextView refreshBtn = new TextView(this);
        refreshBtn.setText("\u21bb"); // ↻
        refreshBtn.setTextColor(TEXT_MUTED);
        refreshBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 21);
        refreshBtn.setGravity(Gravity.CENTER);
        refreshBtn.setContentDescription("Yenile");
        refreshBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (webView == null) return;
                String cur = webView.getUrl();
                if (lastFailedUrl != null) {
                    String retry = lastFailedUrl;
                    lastFailedUrl = null;
                    webView.loadUrl(retry);
                } else if (cur == null || cur.startsWith("data:") || "about:blank".equals(cur)) {
                    webView.loadUrl(targetUrlForCurrentKey());
                } else {
                    webView.reload();
                }
            }
        });
        bar.addView(refreshBtn, new LinearLayout.LayoutParams(dp(44), dp(48)));

        return bar;
    }

    private LinearLayout buildDrawer() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(BG_DRAWER);
        panel.setClickable(true);
        panel.setFocusable(true);
        panel.setElevation(dp(16));

        // Drawer header
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBackgroundColor(BG_DARK);
        header.setPadding(dp(16), dp(14), dp(10), dp(14));

        LinearLayout hText = new LinearLayout(this);
        hText.setOrientation(LinearLayout.VERTICAL);

        TextView hTitle = new TextView(this);
        hTitle.setText("Gol & Oran Analizi");
        hTitle.setTextColor(ACCENT);
        hTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        hTitle.setTypeface(Typeface.DEFAULT_BOLD);
        hText.addView(hTitle);

        TextView hSub = new TextView(this);
        hSub.setText("Tüm Pencereler");
        hSub.setTextColor(TEXT_MUTED);
        hSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        hText.addView(hSub);

        header.addView(hText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView closeBtn = new TextView(this);
        closeBtn.setText("\u2715"); // ✕
        closeBtn.setTextColor(TEXT_MUTED);
        closeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        closeBtn.setGravity(Gravity.CENTER);
        closeBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                closeDrawer();
            }
        });
        header.addView(closeBtn, new LinearLayout.LayoutParams(dp(40), dp(40)));

        panel.addView(header, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        View headerDiv = new View(this);
        headerDiv.setBackgroundColor(BORDER);
        panel.addView(headerDiv, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(1)
        ));

        // Scrollable list of all windows
        ScrollView scroll = new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(true);

        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(0, dp(6), 0, dp(18));

        for (final NavItem item : MAIN_TABS) {
            list.addView(buildNavRow(item));
        }

        // Divider + Extra sub-panels
        View secDiv = new View(this);
        secDiv.setBackgroundColor(BORDER);
        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(1)
        );
        divLp.setMargins(dp(14), dp(10), dp(14), dp(8));
        list.addView(secDiv, divLp);

        TextView secLabel = new TextView(this);
        secLabel.setText("EK PANELLER");
        secLabel.setTextColor(TEXT_MUTED);
        secLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        secLabel.setTypeface(Typeface.DEFAULT_BOLD);
        secLabel.setPadding(dp(18), dp(2), dp(14), dp(4));
        list.addView(secLabel);

        for (final NavItem item : EXTRA_PANELS) {
            list.addView(buildNavRow(item));
        }

        scroll.addView(list, new ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        panel.addView(scroll, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ));

        return panel;
    }

    private LinearLayout buildNavRow(final NavItem item) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(8), dp(2), dp(10), dp(2));

        LinearLayout inner = new LinearLayout(this);
        inner.setOrientation(LinearLayout.HORIZONTAL);
        inner.setGravity(Gravity.CENTER_VERTICAL);
        inner.setPadding(dp(6), dp(10), dp(12), dp(10));

        View indicator = new View(this);
        GradientDrawable indBg = new GradientDrawable();
        indBg.setCornerRadius(dp(2));
        indBg.setColor(ACCENT);
        indicator.setBackground(indBg);
        indicator.setVisibility(View.INVISIBLE);
        LinearLayout.LayoutParams indLp = new LinearLayout.LayoutParams(dp(4), dp(20));
        indLp.setMargins(0, 0, dp(10), 0);
        inner.addView(indicator, indLp);

        TextView tv = new TextView(this);
        tv.setText(item.label);
        tv.setTextColor(TEXT_MAIN);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        inner.addView(tv, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        row.addView(inner, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        row.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                selectItem(item);
            }
        });

        rowViews.put(item.key, inner);
        rowLabels.put(item.key, tv);
        rowIndicators.put(item.key, indicator);
        return row;
    }

    private void selectItem(NavItem item) {
        currentKey = item.key;
        lastFailedUrl = null;
        updateActiveHighlight();
        closeDrawer();

        if (item.externalUrl != null) {
            onMainPanel = false;
            webView.loadUrl(item.externalUrl);
            return;
        }

        if (onMainPanel && webView.getUrl() != null && isMainPanelUrl(webView.getUrl())) {
            String js = "if (typeof showTab === 'function') { showTab('" + item.key
                + "'); history.replaceState(null, '', '#" + item.key + "'); window.scrollTo(0, 0); }";
            webView.evaluateJavascript(js, null);
        } else {
            onMainPanel = true;
            webView.loadUrl(BASE_URL + "#" + item.key);
        }
    }

    private String targetUrlForCurrentKey() {
        for (NavItem it : EXTRA_PANELS) {
            if (it.key.equals(currentKey) && it.externalUrl != null) {
                return it.externalUrl;
            }
        }
        return BASE_URL + "#" + currentKey;
    }

    private boolean isMainTabKey(String key) {
        if (key == null) return false;
        for (NavItem it : MAIN_TABS) {
            if (it.key.equals(key)) return true;
        }
        return false;
    }

    private void syncStateFromUrl(String url) {
        if (url == null || url.startsWith("data:") || "about:blank".equals(url)) return;
        if (isMainPanelUrl(url)) {
            onMainPanel = true;
            String frag = Uri.parse(url).getFragment();
            if (isMainTabKey(frag)) {
                currentKey = frag;
            } else if (!isMainTabKey(currentKey)) {
                currentKey = "ozet";
            }
            updateActiveHighlight();
            return;
        }
        Uri u = Uri.parse(url);
        if ("okira59.github.io".equals(u.getHost())) {
            String path = u.getPath();
            if (path != null && path.startsWith("/gol/guvenli")) {
                onMainPanel = false;
                currentKey = "ext_guvenli";
                updateActiveHighlight();
            } else if (path != null && path.startsWith("/gol/gunluk")) {
                onMainPanel = false;
                currentKey = "ext_gunluk";
                updateActiveHighlight();
            }
        }
    }

    private boolean isMainPanelUrl(String url) {
        if (url == null) return false;
        Uri u = Uri.parse(url);
        if (!"okira59.github.io".equals(u.getHost())) return false;
        String path = u.getPath();
        return "/gol/".equals(path) || "/gol".equals(path) || "/gol/index.html".equals(path);
    }

    private void updateActiveHighlight() {
        String activeTitle = "Gol & Oran Analizi";
        for (NavItem it : MAIN_TABS) {
            if (it.key.equals(currentKey)) activeTitle = it.label;
        }
        for (NavItem it : EXTRA_PANELS) {
            if (it.key.equals(currentKey)) activeTitle = it.label;
        }
        if (titleView != null) {
            titleView.setText(activeTitle);
        }
        for (Map.Entry<String, LinearLayout> entry : rowViews.entrySet()) {
            boolean active = entry.getKey().equals(currentKey);
            LinearLayout inner = entry.getValue();
            TextView tv = rowLabels.get(entry.getKey());
            View ind = rowIndicators.get(entry.getKey());
            if (active) {
                GradientDrawable bg = new GradientDrawable();
                bg.setColor(BG_ACTIVE);
                bg.setCornerRadius(dp(8));
                inner.setBackground(bg);
                if (tv != null) {
                    tv.setTextColor(ACCENT);
                    tv.setTypeface(Typeface.DEFAULT_BOLD);
                }
                if (ind != null) ind.setVisibility(View.VISIBLE);
            } else {
                inner.setBackgroundColor(Color.TRANSPARENT);
                if (tv != null) {
                    tv.setTextColor(TEXT_MAIN);
                    tv.setTypeface(Typeface.DEFAULT);
                }
                if (ind != null) ind.setVisibility(View.INVISIBLE);
            }
        }
    }

    private void openDrawer() {
        drawerOpen = true;
        scrimView.setVisibility(View.VISIBLE);
        scrimView.animate().alpha(1f).setDuration(180).start();
        drawerPanel.setVisibility(View.VISIBLE);
        drawerPanel.animate().translationX(0f).setDuration(200).start();
    }

    private void closeDrawer() {
        drawerOpen = false;
        scrimView.animate().alpha(0f).setDuration(160).withEndAction(new Runnable() {
            @Override
            public void run() {
                if (!drawerOpen) scrimView.setVisibility(View.GONE);
            }
        }).start();
        drawerPanel.animate().translationX(-drawerWidthPx).setDuration(180).withEndAction(new Runnable() {
            @Override
            public void run() {
                if (!drawerOpen) drawerPanel.setVisibility(View.GONE);
            }
        }).start();
    }

    private WebView buildWebView() {
        WebView wv = new WebView(this);
        wv.setBackgroundColor(BG_DARK);

        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setUserAgentString(s.getUserAgentString() + " GolOranAnaliziApp/1.0");

        wv.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri uri = req.getUrl();
                if (uri != null && "okira59.github.io".equals(uri.getHost())) {
                    String path = uri.getPath();
                    if (path != null && path.startsWith("/gol/guvenli")) {
                        onMainPanel = false;
                        currentKey = "ext_guvenli";
                        updateActiveHighlight();
                    } else if (path != null && path.startsWith("/gol/gunluk")) {
                        onMainPanel = false;
                        currentKey = "ext_gunluk";
                        updateActiveHighlight();
                    } else if (path != null && path.startsWith("/gol")) {
                        onMainPanel = true;
                    }
                    return false;
                }
                if (uri != null) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                    } catch (Exception ignored) {}
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (url != null && (url.startsWith("https://") || url.startsWith("http://"))) {
                    lastFailedUrl = null;
                }
                syncStateFromUrl(url);
                if (isMainPanelUrl(url)) {
                    // Hide duplicate horizontal tab bar & external back link inside WebView
                    // since all windows are accessible via the top-left app menu.
                    String cssJs = "(function(){"
                        + "if(!document.getElementById('gol-app-css')){"
                        + "var st=document.createElement('style');"
                        + "st.id='gol-app-css';"
                        + "st.textContent='nav.tabs{display:none!important}header h1{display:none!important}header{padding:6px 12px!important}';"
                        + "document.head.appendChild(st);}"
                        + "if(typeof showTab==='function'){showTab('" + currentKey + "');}"
                        + "})();";
                    view.evaluateJavascript(cssJs, null);
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req != null && req.isForMainFrame()) {
                    Uri reqUri = req.getUrl();
                    String reqUrl = reqUri != null ? reqUri.toString() : null;
                    String retryUrl = (reqUrl != null && reqUrl.startsWith("https://"))
                        ? reqUrl
                        : targetUrlForCurrentKey();
                    lastFailedUrl = retryUrl;
                    String safeRetryUrl = retryUrl
                        .replace("\\", "\\\\")
                        .replace("'", "\\'")
                        .replace("\"", "&quot;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;");
                    String html = "<!doctype html><html><head><meta charset='utf-8'>"
                        + "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                        + "<style>body{margin:0;background:#0f172a;color:#e2e8f0;font:15px/1.5 system-ui,sans-serif;"
                        + "display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;padding:24px;text-align:center}"
                        + "h2{margin:0 0 8px;color:#4ade80}p{color:#94a3b8;margin:0 0 18px}"
                        + "button{background:#4ade80;color:#052e16;border:0;border-radius:10px;padding:10px 22px;font-weight:700;font-size:15px}</style>"
                        + "</head><body><h2>Gol &amp; Oran Analizi</h2>"
                        + "<p>Bağlantı kurulamadı.<br>İnternet bağlantınızı kontrol edip tekrar deneyin.</p>"
                        + "<button onclick=\"location.href='" + safeRetryUrl + "'\">Tekrar Dene</button></body></html>";
                    view.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
                }
            }
        });

        return wv;
    }

    private void handleBack() {
        if (drawerOpen) {
            closeDrawer();
            return;
        }
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
            return;
        }
        if (!"ozet".equals(currentKey)) {
            selectItem(MAIN_TABS[0]);
            return;
        }
        finish();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putString("currentKey", currentKey);
        outState.putBoolean("onMainPanel", onMainPanel);
        if (webView != null) webView.saveState(outState);
    }

    @Override
    public void onBackPressed() {
        handleBack();
    }
}
