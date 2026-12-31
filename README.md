# VibeStation – rádiós tesztverzió

Magyar nyelvű webes stúdió, közös, élő MP3-adás, automatikus lejátszás és ingyenes eSpeak NG magyar gépi hang. Az automatikus szöveg sablonalapú; Google Cloud vagy generatív AI nincs bekötve. A demo nem Icecast-kiszolgáló, a RadioBOSS/SAM élő forrás beküldése még nincs implementálva.

## Render telepítés
1. Hozz létre egy GitHub-kódtárat (Public, ha a Render Public Git Repository opcióját használod). A ZIP-et bontsd ki, a fájlokat a kódtár gyökerébe töltsd fel.
2. Render → New Web Service → Public Git Repository, illeszd be a kódtár URL-jét.
3. Név: vibestation-demo, Runtime: Docker, Branch: main, Instance Type: Free. Dockerfile path: ./Dockerfile.
4. Environment Variables: ADMIN_PASSWORD = egy erős, saját jelszó (ASCII betűkkel, számokkal és jelekkel). Nincs szükség kártyaadatra vagy Google API kulcsra. Ne tedd a jelszót a GitHub-kódtárba.
5. Health Check Path: /health. Deploy Web Service. A Render saját onrender.com címet ad.
6. Nyisd meg a címet. A Stúdióban add meg a jelszót, tölts fel saját vagy engedéllyel használható MP3-at, indítsd az adást és nyomj Hallgatás gombot. Zene nélkül is van magyar bemondás és szünet. Küldd el a webcímet egy második eszközre a közös stream ellenőrzésére.
7. Leállítás: Adás leállítása, majd töröld/szüneteltesd a Render tesztszolgáltatást, ha vége a próbának.

A Render free környezetben az ideiglenes fájlok elveszhetnek; a hálózati stream támogatását éles Renderen még validálni kell. Az ingyenes csomag korlátozza az adatforgalmat és tétlenség esetén elaltatja a szolgáltatást. Az admin API Basic Auth védett; csak HTTPS-en használd, amit a Render biztosít. A nyilvános forráskódba ne kerüljön jelszó vagy jogvédett hanganyag. A feltöltési korlát 20 MB/fájl, a számoké 20, a hallgatóké 12.

## Helyi teszt Dockerrel
```sh
docker build -t vibestation-demo .
docker run --rm -p 10000:10000 -e ADMIN_PASSWORD=valassz-helyi-jelszot vibestation-demo
```
Nyisd meg a http://localhost:10000 címet.
