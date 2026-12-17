import json
import math
import os
import urllib.request

from dotenv import load_dotenv

load_dotenv()
key = os.environ["BHARATGEN_API_KEY"]
L={
"en":"The government is giving free laptops to all students",
"as":"চৰকাৰে সকলো ছাত্ৰ-ছাত্ৰীক বিনামূলীয়াকৈ লেপটপ দিছে",
"bn":"সরকার সব ছাত্রছাত্রীকে বিনামূল্যে ল্যাপটপ দিচ্ছে",
"brx":"सरकारआ गासै फरायसासलायाव बेसेन गैयैयै लेपटप होयो",
"doi":"सरकार सारे विद्यार्थियें गी मुफ्त लैपटॉप देआ करदी ऐ",
"gu":"સરકાર બધા વિદ્યાર્થીઓને મફત લેપટોપ આપી રહી છે",
"hi":"सरकार सभी छात्रों को मुफ्त लैपटॉप दे रही है",
"kn":"ಸರ್ಕಾರ ಎಲ್ಲಾ ವಿದ್ಯಾರ್ಥಿಗಳಿಗೆ ಉಚಿತ ಲ್ಯಾಪ್‌ಟಾಪ್ ನೀಡುತ್ತಿದೆ",
"ks":"سرکار چھِ سارنی طالب علمن مفت لیپ ٹاپ دِوان",
"kok":"सरकार सगळ्या विद्यार्थ्यांक फुकट लॅपटॉप दिता",
"mai":"सरकार सभ छात्र सभकेँ मुफ्त लैपटॉप दऽ रहल अछि",
"ml":"സർക്കാർ എല്ലാ വിദ്യാർത്ഥികൾക്കും സൗജന്യ ലാപ്ടോപ്പ് നൽകുന്നു",
"mni":"সরকারনা স্তুদেন্ত পুম্নমকদা অমম লেপতোপ পীরি",
"mr":"सरकार सर्व विद्यार्थ्यांना मोफत लॅपटॉप देत आहे",
"ne":"सरकारले सबै विद्यार्थीलाई निःशुल्क ल्यापटप दिइरहेको छ",
"or":"ସରକାର ସମସ୍ତ ଛାତ୍ରଛାତ୍ରୀଙ୍କୁ ମାଗଣା ଲାପଟପ ଦେଉଛନ୍ତି",
"pa":"ਸਰਕਾਰ ਸਾਰੇ ਵਿਦਿਆਰਥੀਆਂ ਨੂੰ ਮੁਫ਼ਤ ਲੈਪਟਾਪ ਦੇ ਰਹੀ ਹੈ",
"sa":"सर्वकारः सर्वेभ्यः छात्रेभ्यः निःशुल्कं सङ्गणकं ददाति",
"sat":"ᱥᱚᱨᱠᱟᱨ ᱡᱚᱛᱚ ᱪᱟᱴᱨᱚ ᱠᱚ ᱫᱟᱢ ᱵᱟᱹᱱᱩᱜ ᱞᱮᱯᱴᱚᱯ ᱮᱢ ᱮᱫᱟ",
"sd":"سرڪار سڀني شاگردن کي مفت ليپ ٽاپ ڏئي رهي آهي",
"ta":"அரசு அனைத்து மாணவர்களுக்கும் இலவச லேப்டாப் வழங்குகிறது",
"te":"ప్రభుత్వం విద్యార్థులందరికీ ఉచిత ల్యాప్‌టాప్‌లు ఇస్తోంది",
"ur":"حکومت تمام طلبہ کو مفت لیپ ٹاپ دے رہی ہے",
"tanglish":"Arasu ella maanavargalukkum ilavasa laptop kodukkuthu",
"banglish":"Sarkar sob chhatro-chhatri ke binamulye laptop dichhe",
"tenglish":"Prabhutvam vidyarthulandariki uchita laptops istondi",
}
NEG="Drinking hot water every morning cures coronavirus"
texts=list(L.values())+[NEG]
req=urllib.request.Request("https://api-3cf4b59f.bharatgen.com/v1/embeddings",data=json.dumps({"model":"param2-embedding","input":texts}).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"polyfact/0.1"})
E=[d["embedding"] for d in json.load(urllib.request.urlopen(req,timeout=90))["data"]]
cos=lambda a,b: sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
en,hi,neg=E[0],E[6],E[-1]
print("lang | vs English | vs Hindi | vs unrelated English")
for (k,_),e in zip(L.items(),E): print(f"{k} | {cos(e,en):.3f} | {cos(e,hi):.3f} | {cos(e,neg):.3f}")
