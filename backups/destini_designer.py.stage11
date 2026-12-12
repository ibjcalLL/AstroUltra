"""Destini Designer: multilingual astrology FAQ assistant and curated training queue.

The initial library contains 200 curated question phrasings (20 topics x 10 phrasings),
with English, Bengali and Hindi answers. Unmatched questions are queued locally for
administrator review; they are never silently used as training data.
"""
import difflib
import json
import re
import sqlite3
import time
from pathlib import Path

LANGUAGES = ("en", "bn", "hi")
LANGUAGE_NAMES = {"en": "English", "bn": "বাংলা", "hi": "हिन्दी"}
TOPICS = [["Zodiac signs","রাশিচক্র","राशि चक्र","Astrology divides the zodiac into twelve symbolic signs. Your Sun sign is one part of a wider chart; Moon sign, Ascendant, houses and planetary placements add context. Treat sign descriptions as traditional reflection, not a fixed label.","জ্যোতিষশাস্ত্রে রাশিচক্রকে বারোটি প্রতীকী রাশিতে ভাগ করা হয়। সূর্যরাশি সম্পূর্ণ জন্মছকের একটি অংশ; চন্দ্ররাশি, লগ্ন, ভাব ও গ্রহের অবস্থানও গুরুত্বপূর্ণ। রাশির বর্ণনাকে আত্মপর্যালোচনার ঐতিহ্যগত দৃষ্টিভঙ্গি হিসেবে নিন, স্থির পরিচয় হিসেবে নয়।","ज्योतिष में राशि चक्र को बारह प्रतीकात्मक राशियों में बाँटा जाता है। सूर्य राशि पूरी जन्म कुंडली का केवल एक भाग है; चंद्र राशि, लग्न, भाव और ग्रहों की स्थिति भी संदर्भ देती हैं। राशि-विवरण को पारंपरिक आत्मचिंतन मानें, निश्चित पहचान नहीं।"],["Daily horoscope","দৈনিক রাশিফল","दैनिक राशिफल","A daily horoscope is a broad astrological interpretation for a sign or chart. It can offer prompts for reflection, but it cannot reliably predict specific events. Use your own judgment for important choices.","দৈনিক রাশিফল কোনো রাশি বা জন্মছকের জন্য সাধারণ জ্যোতিষীয় ব্যাখ্যা। এটি ভাবনার খোরাক দিতে পারে, কিন্তু নির্দিষ্ট ঘটনা নির্ভরযোগ্যভাবে বলে দিতে পারে না। গুরুত্বপূর্ণ সিদ্ধান্তে নিজের বিচারবুদ্ধি ব্যবহার করুন।","दैनिक राशिफल किसी राशि या कुंडली की सामान्य ज्योतिषीय व्याख्या है। यह विचार के संकेत दे सकता है, लेकिन घटनाओं की भरोसेमंद भविष्यवाणी नहीं करता। महत्वपूर्ण निर्णय अपने विवेक से लें।"],["Birth chart","জন্মছক","जन्म कुंडली","A birth chart maps the symbolic positions of planets for a birth date, time and place. Accurate birth time and location improve the calculation, especially for the Ascendant and houses. Different astrological traditions may interpret the same chart differently.","জন্মছক জন্মতারিখ, সময় ও স্থানের ভিত্তিতে গ্রহের প্রতীকী অবস্থান দেখায়। সঠিক জন্মসময় ও স্থান বিশেষ করে লগ্ন ও ভাব নির্ণয়ে সহায়ক। বিভিন্ন জ্যোতিষীয় ধারায় একই ছকের ব্যাখ্যা আলাদা হতে পারে।","जन्म कुंडली जन्म तिथि, समय और स्थान के आधार पर ग्रहों की प्रतीकात्मक स्थिति दिखाती है। सही जन्म समय और स्थान लग्न तथा भावों की गणना में विशेष रूप से मदद करते हैं। अलग-अलग ज्योतिष परंपराएँ एक ही कुंडली की अलग व्याख्या कर सकती हैं।"],["Ascendant / Lagna","লগ্ন","लग्न","The Ascendant, or Lagna, is the sign rising on the eastern horizon at birth in many astrological systems. It is used to interpret outward style and house placements. It depends strongly on birth time and location.","অনেক জ্যোতিষীয় পদ্ধতিতে জন্মের সময় পূর্ব দিগন্তে যে রাশি উঠছিল সেটিই লগ্ন। বাহ্যিক প্রকাশ ও ভাবের অবস্থান ব্যাখ্যায় এটি ব্যবহৃত হয়। লগ্ন জন্মসময় ও স্থানের ওপর অনেকটাই নির্ভরশীল।","कई ज्योतिष प्रणालियों में जन्म के समय पूर्वी क्षितिज पर उदित राशि को लग्न कहते हैं। इसका उपयोग बाहरी अभिव्यक्ति और भावों की व्याख्या में होता है। लग्न जन्म समय और स्थान पर बहुत निर्भर करता है।"],["Moon sign","চন্দ্ররাশি","चंद्र राशि","The Moon sign is the zodiac sign occupied by the Moon at birth. Traditional astrology associates it with emotions, habits and inner responses. Exact birth details may be needed when the Moon changes signs near the birth time.","জন্মের সময় চাঁদ যে রাশিতে ছিল সেটিই চন্দ্ররাশি। ঐতিহ্যগত জ্যোতিষে এটি আবেগ, অভ্যাস ও অন্তর্গত প্রতিক্রিয়ার সঙ্গে যুক্ত। জন্মসময়ের কাছাকাছি চাঁদের রাশি পরিবর্তন হলে নির্ভুল তথ্য দরকার হতে পারে।","जन्म के समय चंद्रमा जिस राशि में होता है, वही चंद्र राशि है। पारंपरिक ज्योतिष इसे भावनाओं, आदतों और आंतरिक प्रतिक्रियाओं से जोड़ता है। यदि जन्म समय के आसपास चंद्र राशि बदल रही हो तो सटीक विवरण आवश्यक हो सकते हैं।"],["Sun sign","সূর্যরাশি","सूर्य राशि","The Sun sign is the zodiac sign occupied by the Sun at birth. Popular horoscopes often focus on it, while a full chart includes many other placements. It should not be used alone to describe a whole person.","জন্মের সময় সূর্য যে রাশিতে ছিল সেটিই সূর্যরাশি। জনপ্রিয় রাশিফলে এটি বেশি ব্যবহৃত হয়, কিন্তু পূর্ণ জন্মছকে আরও অনেক অবস্থান থাকে। একজন মানুষকে বোঝার জন্য শুধু সূর্যরাশি যথেষ্ট নয়।","जन्म के समय सूर्य जिस राशि में होता है, वही सूर्य राशि है। लोकप्रिय राशिफल अक्सर इसी पर केंद्रित होते हैं, जबकि पूरी कुंडली में कई अन्य स्थितियाँ होती हैं। किसी व्यक्ति को समझने के लिए केवल सूर्य राशि पर्याप्त नहीं है।"],["Astrological houses","জ্যোতিষের ভাব","ज्योतिष के भाव","Astrological houses divide a chart into life areas such as identity, resources, communication, home, creativity, work, relationships and shared matters. House meanings vary somewhat by tradition and house system.","জ্যোতিষের ভাব জন্মছককে পরিচয়, সম্পদ, যোগাযোগ, পরিবার, সৃজনশীলতা, কাজ, সম্পর্ক ও যৌথ বিষয়ের মতো জীবনের ক্ষেত্রে ভাগ করে। পদ্ধতি ও ধারাভেদে ভাবের অর্থ কিছুটা বদলাতে পারে।","ज्योतिष के भाव कुंडली को पहचान, संसाधन, संवाद, घर, रचनात्मकता, काम, संबंध और साझा मामलों जैसे जीवन क्षेत्रों में बाँटते हैं। भावों के अर्थ परंपरा और भाव-पद्धति के अनुसार कुछ बदल सकते हैं।"],["Planets in astrology","জ্যোতিষে গ্রহ","ज्योतिष में ग्रह","In astrology, planets are treated as symbols for themes such as drive, communication, affection, growth, discipline and change. Their meanings depend on sign, house and aspects, not a single placement alone.","জ্যোতিষে গ্রহকে উদ্যোগ, যোগাযোগ, ভালোবাসা, বৃদ্ধি, শৃঙ্খলা ও পরিবর্তনের মতো বিষয়ের প্রতীক হিসেবে দেখা হয়। তাদের অর্থ রাশি, ভাব ও দৃষ্টির ওপর নির্ভর করে; একটি অবস্থান একা যথেষ্ট নয়।","ज्योतिष में ग्रहों को ऊर्जा, संवाद, स्नेह, विकास, अनुशासन और बदलाव जैसे विषयों का प्रतीक माना जाता है। उनका अर्थ राशि, भाव और दृष्टि पर निर्भर करता है; केवल एक स्थिति से निष्कर्ष नहीं निकालना चाहिए।"],["Mercury retrograde","বুধের বক্রী গতি","बुध वक्री","Mercury retrograde is the apparent backward motion of Mercury as seen from Earth. Astrology traditionally links it with review and communication delays, but astronomy does not show that it causes personal events. Double-check details rather than fear the period.","পৃথিবী থেকে দেখলে বুধের আপাত বিপরীতমুখী চলনকে বুধের বক্রী গতি বলা হয়। জ্যোতিষে এটি পুনর্বিবেচনা ও যোগাযোগে বিলম্বের সঙ্গে যুক্ত, তবে ব্যক্তিগত ঘটনা ঘটায়—এমন বৈজ্ঞানিক প্রমাণ নেই। ভয় না পেয়ে তথ্য যাচাই করুন।","पृथ्वी से देखने पर बुध की दिखाई देने वाली उलटी गति को बुध वक्री कहते हैं। ज्योतिष में इसे समीक्षा और संवाद में देरी से जोड़ा जाता है, लेकिन इसके कारण व्यक्तिगत घटनाएँ होती हैं इसका वैज्ञानिक प्रमाण नहीं है। घबराने के बजाय विवरण जाँचें।"],["Love compatibility","প্রেমের সামঞ্জস্য","प्रेम अनुकूलता","Astrological compatibility compares selected chart factors to explore traditional relationship themes. It cannot determine whether a relationship will succeed. Communication, respect, shared values, safety and mutual effort matter far more in real life.","জ্যোতিষীয় সামঞ্জস্যে সম্পর্কের কিছু ঐতিহ্যগত দিক বোঝার জন্য জন্মছকের নির্দিষ্ট উপাদান তুলনা করা হয়। এতে সম্পর্ক সফল হবে কি না নির্ধারিত হয় না। বাস্তবে যোগাযোগ, সম্মান, মূল্যবোধ, নিরাপত্তা ও পারস্পরিক প্রচেষ্টা বেশি গুরুত্বপূর্ণ।","ज्योतिषीय अनुकूलता में संबंधों के पारंपरिक विषय समझने के लिए कुंडली के कुछ तत्वों की तुलना की जाती है। इससे रिश्ते की सफलता तय नहीं होती। वास्तविक जीवन में संवाद, सम्मान, साझा मूल्य, सुरक्षा और आपसी प्रयास अधिक महत्वपूर्ण हैं।"],["Marriage astrology","বিবাহ জ্যোতিষ","विवाह ज्योतिष","Marriage readings in astrology may examine the seventh house, its ruler, Venus or Jupiter, and compatibility methods used by a tradition. These are cultural interpretations, not guarantees or a substitute for consent and practical relationship judgment.","বিবাহসংক্রান্ত জ্যোতিষীয় পাঠে সপ্তম ভাব, তার অধিপতি, শুক্র বা বৃহস্পতি এবং প্রচলিত সামঞ্জস্য পদ্ধতি দেখা হতে পারে। এগুলি সাংস্কৃতিক ব্যাখ্যা, নিশ্চয়তা নয়; সম্মতি ও বাস্তব সম্পর্কবোধের বিকল্পও নয়।","विवाह संबंधी ज्योतिषीय अध्ययन में सातवाँ भाव, उसका स्वामी, शुक्र या बृहस्पति और परंपरागत मिलान-पद्धतियाँ देखी जा सकती हैं। ये सांस्कृतिक व्याख्याएँ हैं, गारंटी नहीं; सहमति और व्यावहारिक समझ का विकल्प भी नहीं।"],["Career astrology","কর্মজীবন জ্যোতিষ","करियर ज्योतिष","Career astrology traditionally considers the tenth house, its ruler, the sixth house and relevant planetary combinations. Use it as a reflective lens alongside skills, interests, training, opportunities and labor-market realities.","কর্মজীবনসংক্রান্ত জ্যোতিষে সাধারণত দশম ভাব, তার অধিপতি, ষষ্ঠ ভাব ও সংশ্লিষ্ট গ্রহযোগ দেখা হয়। দক্ষতা, আগ্রহ, প্রশিক্ষণ, সুযোগ ও বাস্তব চাকরির বাজারের পাশাপাশি একে আত্মপর্যালোচনার দৃষ্টিভঙ্গি হিসেবে নিন।","करियर ज्योतिष में परंपरागत रूप से दसवाँ भाव, उसका स्वामी, छठा भाव और संबंधित ग्रहयोग देखे जाते हैं। इसे कौशल, रुचि, प्रशिक्षण, अवसर और वास्तविक रोजगार-बाजार के साथ आत्मचिंतन के एक दृष्टिकोण की तरह लें।"],["Money and wealth astrology","অর্থ ও সম্পদ জ্যোতিষ","धन और संपत्ति ज्योतिष","Traditional wealth readings may examine the second and eleventh houses, their rulers and Jupiter or Venus. Astrology cannot forecast investment returns or replace budgeting and qualified financial advice. Avoid making money decisions from a horoscope alone.","ঐতিহ্যগত সম্পদ বিশ্লেষণে দ্বিতীয় ও একাদশ ভাব, তাদের অধিপতি এবং বৃহস্পতি বা শুক্র দেখা হতে পারে। জ্যোতিষ বিনিয়োগের লাভ নির্ভুলভাবে বলতে পারে না এবং বাজেট বা যোগ্য আর্থিক পরামর্শের বিকল্প নয়। শুধু রাশিফল দেখে অর্থের সিদ্ধান্ত নেবেন না।","परंपरागत धन-विचार में दूसरे और ग्यारहवें भाव, उनके स्वामी तथा बृहस्पति या शुक्र देखे जा सकते हैं। ज्योतिष निवेश का लाभ नहीं बता सकता और न ही बजट या योग्य वित्तीय सलाह का विकल्प है। केवल राशिफल के आधार पर धन संबंधी निर्णय न लें।"],["Health astrology","স্বাস্থ্য জ্যোতিষ","स्वास्थ्य ज्योतिष","Some astrological traditions associate chart symbols with wellbeing, but astrology is not a medical diagnostic tool and cannot predict illness. For symptoms, treatment or medication decisions, consult a licensed healthcare professional.","কিছু জ্যোতিষীয় ধারায় জন্মছকের প্রতীককে সুস্থতার সঙ্গে যুক্ত করা হয়, কিন্তু জ্যোতিষ চিকিৎসা নির্ণয়ের পদ্ধতি নয় এবং রোগের পূর্বাভাস দিতে পারে না। উপসর্গ, চিকিৎসা বা ওষুধের সিদ্ধান্তে নিবন্ধিত চিকিৎসকের পরামর্শ নিন।","कुछ ज्योतिष परंपराएँ कुंडली के प्रतीकों को स्वास्थ्य से जोड़ती हैं, लेकिन ज्योतिष चिकित्सा निदान का साधन नहीं है और बीमारी की भविष्यवाणी नहीं कर सकता। लक्षण, इलाज या दवा के लिए पंजीकृत चिकित्सक से सलाह लें।"],["Education astrology","শিক্ষা জ্যোতিষ","शिक्षा ज्योतिष","Education readings may traditionally consider the fourth, fifth and ninth houses and Mercury or Jupiter. They cannot measure ability or guarantee exam results. A study plan, practice, rest and support are more actionable.","শিক্ষা নিয়ে জ্যোতিষীয় ব্যাখ্যায় ঐতিহ্যগতভাবে চতুর্থ, পঞ্চম ও নবম ভাব এবং বুধ বা বৃহস্পতি দেখা হতে পারে। এগুলি মেধা মাপতে বা পরীক্ষার ফল নিশ্চিত করতে পারে না। পড়ার পরিকল্পনা, অনুশীলন, বিশ্রাম ও সহায়তা বেশি কার্যকর।","शिक्षा संबंधी ज्योतिषीय व्याख्या में परंपरागत रूप से चौथा, पाँचवाँ और नौवाँ भाव तथा बुध या बृहस्पति देखे जा सकते हैं। इससे योग्यता नहीं मापी जा सकती और परीक्षा परिणाम की गारंटी नहीं मिलती। अध्ययन योजना, अभ्यास, आराम और सहयोग अधिक उपयोगी हैं।"],["Gemstones","রত্ন","रत्न","Gemstone recommendations vary widely across astrological schools and are not scientifically established treatments. Consider cost, authenticity, allergies and cultural meaning; never replace medical care or make expensive purchases under pressure.","জ্যোতিষে রত্নের পরামর্শ বিভিন্ন ধারায় অনেক আলাদা এবং এগুলি বৈজ্ঞানিকভাবে প্রমাণিত চিকিৎসা নয়। দাম, আসল-নকল, অ্যালার্জি ও সাংস্কৃতিক অর্থ বিবেচনা করুন; চিকিৎসার বিকল্প করবেন না বা চাপে দামি রত্ন কিনবেন না।","ज्योतिष में रत्नों की सलाह अलग-अलग परंपराओं में बहुत भिन्न होती है और ये वैज्ञानिक रूप से प्रमाणित उपचार नहीं हैं। कीमत, असलियत, एलर्जी और सांस्कृतिक अर्थ पर विचार करें; चिकित्सा का विकल्प न मानें और दबाव में महँगी खरीद न करें।"],["Numerology","সংখ্যাতত্ত্ব","अंक ज्योतिष","Numerology assigns symbolic meanings to numbers derived from names or dates. Methods differ, and interpretations are for reflection or entertainment rather than scientifically validated prediction. Keep personal details private when using online calculators.","সংখ্যাতত্ত্বে নাম বা তারিখ থেকে পাওয়া সংখ্যাকে প্রতীকী অর্থ দেওয়া হয়। পদ্ধতি ভিন্ন হতে পারে; ব্যাখ্যা আত্মপর্যালোচনা বা বিনোদনের জন্য, বৈজ্ঞানিকভাবে প্রমাণিত ভবিষ্যদ্বাণী নয়। অনলাইন ক্যালকুলেটরে ব্যক্তিগত তথ্য গোপন রাখুন।","अंक ज्योतिष में नाम या तारीख से निकली संख्याओं को प्रतीकात्मक अर्थ दिए जाते हैं। पद्धतियाँ अलग हो सकती हैं; व्याख्याएँ आत्मचिंतन या मनोरंजन के लिए हैं, वैज्ञानिक रूप से प्रमाणित भविष्यवाणी नहीं। ऑनलाइन कैलकुलेटर में निजी जानकारी सुरक्षित रखें।"],["Dosha and Manglik","দোষ ও মাঙ্গলিক","दोष और मांगलिक","Terms such as Manglik dosha belong to particular Hindu astrological traditions and are calculated differently by schools. They should not be used to stigmatize or pressure anyone. Ask which method is being used and consider the full context.","মাঙ্গলিক দোষের মতো ধারণা নির্দিষ্ট হিন্দু জ্যোতিষীয় ধারার অংশ এবং বিভিন্ন পদ্ধতিতে হিসাব আলাদা হতে পারে। কাউকে হেয় করা বা চাপ দেওয়ার জন্য এগুলি ব্যবহার করা উচিত নয়। কোন পদ্ধতি নেওয়া হচ্ছে জেনে পূর্ণ প্রেক্ষাপট বিবেচনা করুন।","मांगलिक दोष जैसे शब्द कुछ हिंदू ज्योतिष परंपराओं से जुड़े हैं और अलग-अलग पद्धतियों में गणना बदल सकती है। किसी को कलंकित करने या दबाव डालने के लिए इनका उपयोग न करें। प्रयुक्त पद्धति पूछें और पूरा संदर्भ देखें।"],["Kundli matching","কুণ্ডলী মিল","कुंडली मिलान","Kundli matching is a traditional compatibility practice in some South Asian communities. Scoring systems and interpretations vary. It should never override free consent, personal compatibility, safety, shared values or a person's right to choose.","কুণ্ডলী মিল দক্ষিণ এশিয়ার কিছু সম্প্রদায়ে প্রচলিত সামঞ্জস্য বিচার। নম্বর ও ব্যাখ্যার পদ্ধতি ভিন্ন হয়। এটি কখনোই স্বাধীন সম্মতি, ব্যক্তিগত সামঞ্জস্য, নিরাপত্তা, মূল্যবোধ বা নিজের জীবনসঙ্গী বেছে নেওয়ার অধিকারকে ছাপিয়ে যেতে পারে না।","कुंडली मिलान दक्षिण एशिया के कुछ समुदायों में प्रचलित अनुकूलता की परंपरा है। अंक और व्याख्या-पद्धतियाँ अलग होती हैं। इसे स्वतंत्र सहमति, व्यक्तिगत अनुकूलता, सुरक्षा, साझा मूल्यों या जीवनसाथी चुनने के अधिकार से ऊपर न रखें।"],["Astrological remedies","জ্যোতিষীয় প্রতিকার","ज्योतिषीय उपाय","Astrological remedies differ by tradition and may include prayer, reflection or charitable acts. No remedy is guaranteed to change events. Avoid costly or coercive claims, and never stop prescribed treatment or ignore professional advice.","জ্যোতিষীয় প্রতিকার ধারাভেদে আলাদা; প্রার্থনা, আত্মপর্যালোচনা বা দান থাকতে পারে। কোনো প্রতিকার ঘটনা বদলাবে—এমন নিশ্চয়তা নেই। ব্যয়বহুল বা জবরদস্তিমূলক দাবি এড়িয়ে চলুন এবং চিকিৎসা বা পেশাদার পরামর্শ বন্ধ করবেন না।","ज्योतिषीय उपाय परंपरा के अनुसार अलग होते हैं; इनमें प्रार्थना, आत्मचिंतन या दान शामिल हो सकते हैं। कोई उपाय घटनाएँ बदलने की गारंटी नहीं देता। महँगे या दबावपूर्ण दावों से बचें और निर्धारित इलाज या पेशेवर सलाह न छोड़ें।"]]
QUESTION_TEMPLATES = {
    "en": ["What does {t} mean in astrology?","How is {t} interpreted?","Why is {t} important in a birth chart?","What should I know about {t}?","Can {t} affect my life?","How do astrologers read {t}?","What details are needed to understand {t}?","What are common myths about {t}?","Can you explain {t} simply?","What should I ask an astrologer about {t}?"],
    "bn": ["জ্যোতিষে {t} বলতে কী বোঝায়?","{t}-এর ব্যাখ্যা কীভাবে করা হয়?","জন্মছকে {t} কেন গুরুত্বপূর্ণ?","{t} সম্পর্কে আমার কী জানা উচিত?","{t} কি আমার জীবনে প্রভাব ফেলতে পারে?","জ্যোতিষীরা {t} কীভাবে বিচার করেন?","{t} বুঝতে কী তথ্য দরকার?","{t} নিয়ে প্রচলিত ভুল ধারণা কী?","{t} সহজভাবে বুঝিয়ে বলুন।","{t} নিয়ে জ্যোতিষীকে কী প্রশ্ন করা উচিত?"],
    "hi": ["ज्योतिष में {t} का क्या अर्थ है?","{t} की व्याख्या कैसे की जाती है?","जन्म कुंडली में {t} क्यों महत्वपूर्ण है?","मुझे {t} के बारे में क्या जानना चाहिए?","क्या {t} मेरे जीवन को प्रभावित कर सकता है?","ज्योतिषी {t} को कैसे देखते हैं?","{t} समझने के लिए कौन-सी जानकारी चाहिए?","{t} से जुड़े आम मिथक क्या हैं?","{t} को सरल भाषा में समझाएँ।","{t} के बारे में ज्योतिषी से क्या पूछना चाहिए?"],
}

def _normalise(value):
    value = str(value or "").casefold()
    return " ".join(re.findall(r"[^\W_]+", value, flags=re.UNICODE))

def _tokens(value):
    ignored = {"what", "does", "how", "why", "can", "the", "is", "a", "an", "in", "my", "to", "about", "কী", "কি", "কেন", "কিভাবে", "কীভাবে", "में", "का", "की", "क्या", "कैसे", "और"}
    return {token for token in _normalise(value).split() if len(token) > 1 and token not in ignored}

def _build_faqs():
    records = []
    for topic_index, topic in enumerate(TOPICS):
        for variant in range(10):
            records.append({
                "id": "faq-%03d" % (topic_index * 10 + variant + 1),
                "category": topic[0],
                "questions": {
                    lang: QUESTION_TEMPLATES[lang][variant].format(t=topic[{"en": 0, "bn": 1, "hi": 2}[lang]])
                    for lang in LANGUAGES
                },
                "answers": {lang: topic[3 + {"en": 0, "bn": 1, "hi": 2}[lang]] for lang in LANGUAGES},
                "source": "curated"
            })
    return records

CURATED_FAQS = _build_faqs()

class DestiniDesigner:
    def __init__(self, database_path=None):
        self.database_path = str(database_path or (Path.home() / ".astrotrinity_ultra" / "destini_designer.db"))
        Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def _init_db(self):
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS pending_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL UNIQUE,
                language TEXT NOT NULL,
                created INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            );
            CREATE TABLE IF NOT EXISTS custom_faqs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question_en TEXT NOT NULL,
                question_bn TEXT NOT NULL,
                question_hi TEXT NOT NULL,
                answer_en TEXT NOT NULL,
                answer_bn TEXT NOT NULL,
                answer_hi TEXT NOT NULL,
                created INTEGER NOT NULL
            );
            """)

    def answer(self, question, language="en"):
        language = language if language in LANGUAGES else "en"
        clean = _normalise(question)
        if not clean:
            return {"matched": False, "answer": self._fallback(language), "suggestions": self.suggestions(language), "queued": False}
        candidates = []
        for item in CURATED_FAQS:
            candidate = _normalise(item["questions"][language])
            ratio = difflib.SequenceMatcher(None, clean, candidate).ratio()
            left, right = _tokens(clean), _tokens(candidate)
            overlap = len(left & right) / max(1, len(left | right))
            score = max(ratio, overlap)
            if not (left & right):
                score *= 0.35
            if clean in candidate or candidate in clean:
                score = max(score, 0.82)
            candidates.append((score, item))
        for item in self.custom_faqs():
            candidate = _normalise(item["questions"][language])
            score = difflib.SequenceMatcher(None, clean, candidate).ratio()
            left, right = _tokens(clean), _tokens(candidate)
            score = max(score, len(left & right) / max(1, len(left | right)))
            candidates.append((score, item))
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        best_score, best = candidates[0] if candidates else (0, None)
        if best and best_score >= 0.32:
            return {
                "matched": True, "score": round(best_score, 3),
                "answer": best["answers"][language],
                "category": best["category"],
                "matched_question": best["questions"][language],
                "suggestions": self._related_suggestions(best, language),
                "queued": False
            }
        self.submit_question(question, language)
        return {
            "matched": False, "answer": self._fallback(language),
            "suggestions": self.suggestions(language), "queued": True
        }

    def _related_suggestions(self, matched, language="en", limit=4):
        language = language if language in LANGUAGES else "en"
        selected = []
        seen = {matched.get("category")}
        for item in CURATED_FAQS:
            if item["category"] not in seen:
                selected.append(item["questions"][language])
                seen.add(item["category"])
            if len(selected) >= max(1, min(limit, 8)):
                break
        return selected

    def suggestions(self, language="en", limit=5):
        language = language if language in LANGUAGES else "en"
        # One starter question per topic, rather than ten near-duplicates.
        return [
            item["questions"][language]
            for item in CURATED_FAQS[::10][:max(1, min(limit, 10))]
        ]

    def submit_question(self, question, language="en"):
        question = str(question or "").strip()[:500]
        if not question:
            return False
        language = language if language in LANGUAGES else "en"
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO pending_questions(question, language, created) VALUES (?, ?, ?)",
                (question, language, int(time.time()))
            )
        return True

    def pending_questions(self, limit=50):
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, question, language, created FROM pending_questions WHERE status='pending' ORDER BY created DESC LIMIT ?",
                (max(1, min(int(limit), 100)),)
            ).fetchall()
        return [dict(row) for row in rows]

    def add_custom_faq(self, questions, answers, pending_id=None):
        questions = {lang: str(questions.get(lang, "")).strip()[:500] for lang in LANGUAGES}
        answers = {lang: str(answers.get(lang, "")).strip()[:3000] for lang in LANGUAGES}
        if not all(questions.values()) or not all(answers.values()):
            raise ValueError("Provide the question and answer in English, Bengali and Hindi.")
        with self._connect() as db:
            db.execute(
                """INSERT INTO custom_faqs
                (question_en, question_bn, question_hi, answer_en, answer_bn, answer_hi, created)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (questions["en"], questions["bn"], questions["hi"],
                 answers["en"], answers["bn"], answers["hi"], int(time.time()))
            )
            if pending_id is not None:
                db.execute(
                    "UPDATE pending_questions SET status='trained' WHERE id=?",
                    (int(pending_id),)
                )
        return True

    def custom_faqs(self):
        with self._connect() as db:
            rows = db.execute("SELECT * FROM custom_faqs ORDER BY id DESC").fetchall()
        return [{
            "id": "custom-%s" % row["id"],
            "category": "Community trained",
            "questions": {lang: row["question_" + lang] for lang in LANGUAGES},
            "answers": {lang: row["answer_" + lang] for lang in LANGUAGES},
            "source": "admin-approved"
        } for row in rows]

    @staticmethod
    def _fallback(language):
        return {
            "en": "I haven't learned a reliable answer for that question yet. I've added it to the review queue. Please try a related question below. Astrology is a traditional interpretive practice, not a guaranteed prediction.",
            "bn": "এই প্রশ্নটির নির্ভরযোগ্য উত্তর এখনও আমার শেখা নেই। পর্যালোচনার তালিকায় যোগ করেছি। নিচের সম্পর্কিত প্রশ্নটি করতে পারেন। জ্যোতিষ একটি ঐতিহ্যগত ব্যাখ্যাপদ্ধতি, নিশ্চিত ভবিষ্যদ্বাণী নয়।",
            "hi": "इस प्रश्न का विश्वसनीय उत्तर अभी मेरी जानकारी में नहीं है। मैंने इसे समीक्षा सूची में जोड़ दिया है। नीचे दिए गए संबंधित प्रश्न पूछ सकते हैं। ज्योतिष एक पारंपरिक व्याख्या-पद्धति है, निश्चित भविष्यवाणी नहीं।"
        }[language]
