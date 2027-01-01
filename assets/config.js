/* Mahmoud Sayed Kora — إعدادات التشغيل
 *
 * النسخة الحالية بتشتغل من data/snapshot.json (ملف ثابت بيتولد من build.py).
 * عشان النتايج تتحدث لوحدها من API، املأ القسم live تحت وخلّي enabled = true.
 *
 * ⚠️ أي مفتاح بيتحط هنا بيتشاف في المتصفح. للنسخة المنشورة:
 *    - يا إما تستخدم مفتاح الخطة المجانية بس (100 طلب/يوم) وتقبل إنه ظاهر،
 *    - يا إما تحط بروكسي صغير (Cloudflare Worker / Vercel function) وتحط هنا عنوانه
 *      في proxyUrl، والمفتاح يفضل على السيرفر.
 */
window.ELDOC_CONFIG = {
  snapshotUrl: "data/snapshot.json",

  /* كل كام ثانية نعيد تحميل ملف البيانات الثابت (0 = مقفول) */
  autoRefreshSeconds: 0,

  live: {
    enabled: false,
    provider: "apifootball",        // "apifootball" أو "thesportsdb"
    endpoint: "https://v3.football.api-sports.io",
    key: "",                         // مفتاح API-Football (الخطة المجانية)
    proxyUrl: "",                    // اختياري: بروكسي بيضيف المفتاح من السيرفر
    pollSeconds: 60,
    season: 2026,
    leagues: { egypt: 233, epl: 39 },
    /* أسماء الفرق عند المزوّد → الاسم اللي على الموقع */
    teamMap: {
      "Al Ahly": "الأهلي",
      "Zamalek": "الزمالك",
      "Pyramids": "بيراميدز",
      "Pyramids FC": "بيراميدز",
      "Cleopatra FC": "سيراميكا كليوباترا",
      "Ceramica Cleopatra": "سيراميكا كليوباترا",
      "Modern Sport": "مودرن سبورت",
      "Modern Sport Club": "مودرن سبورت",
      "Ittihad Alexandria": "الاتحاد السكندري",
      "Zed FC": "زد",
      "ZED": "زد",
      "El Sharkia Enppi": "الشرقية إنبي",
      "Enppi": "الشرقية إنبي",
      "El Mokawloon": "المقاولون العرب",
      "Al-Mokawloon al-Arab": "المقاولون العرب",
      "El Masry": "المصري",
      "Bank El Ahly": "البنك الأهلي",
      "Smouha": "سموحة",
      "Ghazl El Mahalla": "غزل المحلة",
      "Wadi Degla": "وادي دجلة",
      "Qanah": "القناة",
      "Tala'ea El Gaish": "طلائع الجيش",
      "Abo Qir Fertilizers": "أبو قير للأسمدة",
      "Suez Petrojet": "م. السويس بتروجت",
      "Petrol Asyut": "بترول أسيوط",
      "El Gouna": "الجونة",
      "Arsenal": "أرسنال",
      "Manchester City": "مانشستر سيتي",
      "Brighton": "برايتون",
      "Liverpool": "ليفربول",
      "Leeds": "ليدز يونايتد",
      "Brentford": "برينتفورد",
      "Chelsea": "تشيلسي",
      "Aston Villa": "أستون فيلا",
      "Newcastle": "نيوكاسل",
      "Bournemouth": "بورنموث",
      "Hull City": "هال سيتي",
      "Tottenham": "توتنهام",
      "Nottingham Forest": "نوتنجهام فورست",
      "Everton": "إيفرتون",
      "Manchester United": "مانشستر يونايتد",
      "Sunderland": "سندرلاند",
      "Coventry": "كوفنتري سيتي",
      "Fulham": "فولام",
      "Crystal Palace": "كريستال بالاس",
      "Ipswich": "إبسويتش تاون"
    }
  }
};
