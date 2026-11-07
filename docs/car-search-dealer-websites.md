# Car-search: every dealer website shown in the app

Source: live `car_search.db` on the EC2 host, `listings` table, pulled 2026-10-04. Site = hostname of the listing link (`listing_url`). Listings = all rows ever stored for that dealer+site; active = still in the current sweep.

Totals (dealers only): 430 distinct sellers, 421 distinct websites, 2471 listings (1377 active).

## Dealers linking to their own website (426 rows)

| Dealer | City, ST | Website | Listings | Active |
|---|---|---|---:|---:|
| 1-800 Get A Car Outlet | Mount Clemens, MI | 1800getacaroutlet.com | 1 | 1 |
| 1st Prime Auto Llc | Toledo, OH | 1stprimeauto.com | 1 | 1 |
| 2k Motors | Eastpointe, MI | 2kmotorsllc.com | 1 | 1 |
| 4 Real Automotive | Livonia, MI | 4-real-automotive-livonia-mi.salesrater.com | 1 | 1 |
| 4 Real Automotive | Livonia, MI | 4realautomotive.com | 1 | 0 |
| A 2 Z Auto Sales | Mount Morris, MI | a2zautosalesllc.com | 1 | 1 |
| A+ Motors | Madison Heights, MI | aplusmotorsllc.com | 1 | 1 |
| Abi Auto Sales Llc | Detroit, MI | ab1auto.com | 1 | 0 |
| Al Serra Chevrolet | Grand Blanc, MI | alserrachevy.com | 2 | 1 |
| Alex Auto Sales Inc | Warren, MI | alexautosales.net | 1 | 1 |
| All Approved Auto Sales | Roseville, MI | allapprovedsales.com | 1 | 1 |
| Armani Auto Sales Inc | River Rouge, MI | armaniautosale.com | 1 | 0 |
| Art Moehn Auto Group | Jackson, MI | artmoehn.com | 2 | 0 |
| Art Moehn Chevrolet Honda | Jackson, MI | art-moehn-chevrolet-honda-jackson-mi.salesrater.com | 6 | 5 |
| Art Moehn Honda | Jackson, MI | artmoehnhonda.com | 3 | 1 |
| Aston Martin Detroit | Troy, MI | astonmartinmichigan.com | 2 | 1 |
| Atchinson Ford | Belleville, MI | ezcarapproval.com | 1 | 0 |
| Audi Bay City | Bay City, MI | audibaycity.com | 1 | 1 |
| Auto Depot Of Michigan | Mount Morris, MI | autodepotmi.com | 1 | 1 |
| Auto Finance Center | Ypsilanti, MI | autofind.com | 1 | 1 |
| Auto Sales & Services 4 Less, Llc. | Detroit, MI | autosales4less.com | 1 | 0 |
| Autohaven Llc | Shelby Township, MI | myautohaven.com | 2 | 2 |
| Automania | Dearborn Heights, MI | automaniami.com | 1 | 1 |
| Automotive Group Llc | Detroit, MI | automotivegroupllc.com | 1 | 1 |
| Averys Auto Group | Lapeer, MI | averysautogroup.com | 3 | 2 |
| Avis Ford | Southfield, MI | avisford.com | 1 | 0 |
| Back On Track Auto Sales | Hamtramck, MI | backontrackdetroit.com | 2 | 1 |
| Baker Chrysler Dodge Jeep RAM | Lowell, MI | bakerchryslerdodgejeepramlowell.com | 1 | 0 |
| Ballas Chevrolet | Swanton, OH | ballaschevrolet.com | 1 | 1 |
| Bankruptcy Auto Loans Now | Flint Township, MI | bankruptcyautoloansnow.com | 1 | 0 |
| Battle Creek Honda | Springfield, MI | battlecreekhonda.com | 8 | 4 |
| Bell Ford | Adrian, MI | bellfordofadrian.com | 2 | 0 |
| Ben Davis Chevrolet | Auburn, IN | bendavischevrolet.com | 1 | 1 |
| Bentley Troy | Troy, MI | bentleytroy.com | 1 | 1 |
| Best Angola | Angola, IN | bestdealautosalesonline.com | 1 | 0 |
| Best Auburn | Auburn, IN | bestdealautosalesonline.com | 1 | 0 |
| Best Of Michigan Auto Sales | Detroit, MI | bestofmichiganautosales.com | 1 | 1 |
| Big #1 Inc | Brownstown Charter Township, MI | big4autosales.com | 1 | 1 |
| Bill Brown Ford | Livonia, MI | billbrownford.net | 1 | 1 |
| Blake Hollenbeck Auto Sales | Greenville, MI | blakehollenbeckinc.net | 4 | 1 |
| Blue Collar Auto Sales & Finance | Imlay City, MI | bluecollarasf.com | 2 | 0 |
| Bmw Of Bloomfield Hills | Bloomfield Hills, MI | bmwbloomfieldhills.com | 10 | 7 |
| Bmw Of Farmington Hills | Farmington Hills, MI | bmwfarmingtonhills.com | 5 | 2 |
| Bmw Of Grand Blanc | Grand Blanc, MI | bmwgrandblanc.com | 6 | 6 |
| Bmw Of Okemos | Okemos, MI | bmwofokemos.com | 3 | 3 |
| Bmw Of Rochester Hills | Shelby Township, MI | bmwofrochesterhills.com | 3 | 2 |
| Bmw Of Toledo | Toledo, OH | bmwoftoledo.com | 6 | 3 |
| Bob Maxey Lincoln | Detroit, MI | bobmaxeylincoln.com | 1 | 1 |
| Bobilya Chrysler Dodge Jeep Ram | Coldwater, MI | bobilyachryslerdge.com | 1 | 1 |
| Brighton Ford Inc | Brighton, MI | brightonford.com | 1 | 1 |
| Broadmoor Motors Hastings | Middleville, MI | broadmoormotors.com | 1 | 0 |
| Brokers And Sellers | Taylor, MI | brokersandsellers.com | 1 | 1 |
| Brondes Ford Maumee | Maumee, OH | brondesfordmaumee.com | 1 | 0 |
| Brondes Ford Toledo | Toledo, OH | brondesfordtoledo.com | 1 | 1 |
| Brown Honda | Toledo, OH | brownhonda.com | 36 | 20 |
| Bud & Doug Walters Auto Sales | Kalamazoo, MI | waltersautos.com | 1 | 1 |
| Capital Honda | Okemos, MI | capital-honda.com | 19 | 10 |
| Capitol Auto Sales | Lansing, MI | capitolautosalesmi.com | 3 | 1 |
| Car Zone Sales | Otsego, MI | carzonesales.com | 1 | 1 |
| Carey Ford | Carey, OH | careyfordohio.com | 1 | 1 |
| Carmart | Dearborn Heights, MI | preownedcarmart.com | 1 | 1 |
| Carventure Inc | Lansing, MI | carventureinc.com | 2 | 2 |
| Carzby | Fenton, MI | carzby.com | 3 | 3 |
| Cawood Honda | Port Huron, MI | cawoodauto.com | 12 | 6 |
| Champion Buick Gmc Of Brighton | Brighton, MI | championgmcbuick.com | 1 | 1 |
| Champion Chrysler Jeep Dodge Ram Of Lansing | Lansing, MI | championrocks.com | 1 | 0 |
| Champion Hargreaves Chevrolet | Royal Oak, MI | mhchevy.com | 1 | 1 |
| Charlie's Dodge Chrysler Jeep Ram | Maumee, OH | charliesdodge.com | 1 | 0 |
| City Of Cars | Troy, MI | cityofcars.com | 1 | 0 |
| City Wide Auto Credit West | Toledo, OH | citywideautocredit.com | 1 | 1 |
| Clift Buick Gmc | Adrian, MI | cliftauto.com | 1 | 1 |
| Comodo Motors | Caledonia, MI | comodomotors.com | 1 | 0 |
| Conely Auto Sales, Service And Rental | Brighton, MI | autofind.com | 3 | 3 |
| Connect Auto Sales | Dearborn Heights, MI | connectautosales.com | 4 | 3 |
| Corkle Auto Sales Inc | Angola, IN | corkleauto.com | 1 | 1 |
| Dave White Acura | Sylvania, OH | davewhiteacura.com | 2 | 2 |
| Davison Motorsports | Holly, MI | davisonauto-financing.com | 1 | 1 |
| Decisive Auto Sales | Shelby Township, MI | decisiveautosales.com | 1 | 0 |
| DeNooyer Automotive | Kalamazoo, MI | denooyerautomotive.com | 1 | 1 |
| Denooyer Chevrolet | Kalamazoo, MI | denooyer.com | 1 | 1 |
| Derrow Chevrolet | Ottawa, OH | derrowchevrolet.com | 1 | 0 |
| Dick Genthe Chevrolet Inc | Southgate, MI | genthe.com | 2 | 2 |
| Dj's Auto Sales | Lansing, MI | djsautocarsales.com | 1 | 1 |
| Don Tester Ford Inc | Norwalk, OH | dontester.com | 1 | 1 |
| Drive Time Motor Sales | Adrian, MI | drivetimemotorsales.com | 1 | 1 |
| Driveautosmart Defiance | Defiance, OH | driveautosmart.com | 1 | 1 |
| Driveautosmart Hamler | Hamler, OH | driveautosmart.com | 2 | 1 |
| Drivehub Auto Sales | Warren, MI | drivehubdeals.com | 1 | 1 |
| Drivetime Eastpointe | Eastpointe, MI | drivetime.com | 3 | 0 |
| Drivetime Taylor | Taylor, MI | drivetime.com | 2 | 0 |
| Dth Finance Llc | Toledo, OH | toledoautofinancecenter.com | 1 | 0 |
| Dunn Chevrolet | Oregon, OH | dunnchevy.com | 2 | 2 |
| Dynasty Auto Sales | Eastpointe, MI | dynastyautosalesmi.com | 1 | 1 |
| Eastside Auto Sales | Kalamazoo, MI | eastsideautosalesmi.com | 1 | 1 |
| Easy Car Financial | Wyandotte, MI | easycarfinancialmi.com | 1 | 0 |
| Elder Hyundai | Macomb, MI | elderhyundai.com | 5 | 3 |
| Elizabeth Lake Auto Sales | Waterford Township, MI | elizabethlakeauto.com | 9 | 6 |
| Empire Auto Collection | Warren, MI | empireautocollection.com | 1 | 0 |
| Empire Motors Of Lansing | Lansing, MI | empiremotorsmi.com | 2 | 1 |
| Enterprise Car Sales Farmington Hills | Farmington Hills, MI | enterprisecarsales.com | 1 | 1 |
| Enterprise Car Sales Kentwood | Kentwood, MI | enterprisecarsales.com | 1 | 1 |
| Enterprise Car Sales Warren | Warren, MI | enterprisecarsales.com | 1 | 1 |
| Exceptional Motorcar | Defiance, OH | exceptionalmotorcar.com | 3 | 3 |
| Extreme Dodge Chrysler Jeep Ram | Jackson, MI | extremedodgedodgetruck.com | 2 | 1 |
| F & M Auto Sales | Detroit, MI | fandmautosales.com | 1 | 0 |
| Fab Auto Inc | Roseville, MI | fabautosales.com | 1 | 0 |
| Feldman Chevrolet Of Lansing | Lansing, MI | feldmanchevyoflansing.com | 2 | 2 |
| Feldman Chevrolet Of Livonia | Livonia, MI | feldmanchevyoflivonia.com | 2 | 1 |
| Feldman Chevrolet Of New Hudson | New Hudson, MI | feldmanchevyofnewhudson.com | 1 | 1 |
| Feldman Chevrolet Of Novi | Novi, MI | feldmanchevyofnovi.com | 3 | 3 |
| Feldman Hyundai Of New Hudson | New Hudson, MI | feldmanhyundai.com | 3 | 3 |
| Firelands Chrysler Dodge Jeep Ram | Sandusky, OH | firelandscdjr.com | 1 | 1 |
| Firelands Honda | Sandusky, OH | firelandshonda.com | 21 | 14 |
| Firelands Toyota | Sandusky, OH | firelandstoyota.com | 21 | 8 |
| First Choice Auto Finance | Toledo, OH | firstchoiceautofinance.com | 1 | 1 |
| Fischer Honda | Ypsilanti, MI | fischerhonda.com | 19 | 14 |
| Five Star Auto Center | Detroit, MI | fivestarautomi.com | 1 | 1 |
| Ford of Macomb | Macomb, MI | fordofmacomb.com | 1 | 1 |
| Fox Ann Arbor Hyundai | Ann Arbor, MI | foxannarborhyundai.com | 5 | 2 |
| Fox Chevrolet | Rochester Hills, MI | chevybyfox.com | 2 | 1 |
| Fox Ford Grand Rapids | Kentwood, MI | foxfordusa.com | 1 | 1 |
| Fox Honda Grand Rapids | Grand Rapids, MI | foxhonda.com | 20 | 12 |
| Fox Hyundai Grand Rapids | Kentwood, MI | foxhyundai.com | 7 | 4 |
| Fox Kia South | Grand Rapids, MI | foxkiasouth.com | 3 | 2 |
| Fox Maple Hill Subaru | Kalamazoo, MI | foxmaplehillsubaru.com | 1 | 0 |
| Fox Subaru Macomb | Macomb, MI | foxsubarumacomb.com | 1 | 1 |
| Fox Toyota | Rochester Hills, MI | toyotabyfox.com | 35 | 16 |
| Fred Grande Ford | Casco, MI | fredgrandeford.com | 1 | 1 |
| Friendly Ford Inc | Monroe, MI | yourfriendlyford.com | 1 | 1 |
| Frontline Automotive Services | Carleton, MI | frontlineautomotive.com | 2 | 1 |
| Galeana's Van Dyke Dodge | Warren, MI | galeanasvandykedodge.net | 2 | 2 |
| Garber Chrysler Dodge Jeep Ram | Saginaw, MI | garberchryslerdodgeramjeep.com | 2 | 1 |
| Garber Hyundai | Saginaw, MI | garberhyundai.com | 3 | 2 |
| Genesis Of Macomb | Macomb, MI | genesisofmacomb.com | 1 | 1 |
| George's Used Cars | Brownstown Charter Township, MI | georgesapproval.com | 2 | 0 |
| George's Used Cars | Brownstown Township, MI | georgesapproval.net | 2 | 2 |
| Germain Lexus Of Ann Arbor | Ann Arbor, MI | lexusofannarbor.com | 13 | 3 |
| Germain Toyota Of Dundee | Dundee, MI | germaintoyotaofdundee.com | 24 | 10 |
| Ghazal Auto | Springfield, MI | ghazalauto.com | 1 | 1 |
| Glassman Auto Group | Southfield, MI | glassmanautogroup.com | 5 | 1 |
| Glassman Hyundai | Southfield, MI | glassmanhyundai.com | 3 | 2 |
| Glassman Kia | Southfield, MI | glassmankia.com | 3 | 2 |
| Go 2 Motors | Redford, MI | go2motors.com | 1 | 1 |
| Go Auto Sales | Toledo, OH | goautosalesusa.com | 2 | 2 |
| Golling Chevrolet Inc | Wayne, MI | gollingchevrolet.com | 2 | 2 |
| Golling Chrysler Dodge Jeep Ram Of Bloomfield | Bloomfield Township, MI | gollingchryslerjeepdodge.com | 1 | 0 |
| Golling Chrysler Dodge Jeep Ram Of Grosse Pointe | Detroit, MI | gollinggrossepointe.com | 1 | 0 |
| Golling Kia Of Madison Heights | Madison Heights, MI | gollingkia.com | 1 | 0 |
| Golling Toyota Of Warren | Warren, MI | gollingtoyota.com | 46 | 20 |
| Gr Auto Gallery | Kentwood, MI | grautogallery.com | 1 | 1 |
| Graff Family Of Dealerships | Davison, MI | inventory.hankgraff.com | 4 | 3 |
| Grand Blanc Nissan | Grand Blanc, MI | grandblancnissan.net | 1 | 1 |
| Gravity Auto Sales | Eastpointe, MI | gravityautosales.com | 1 | 1 |
| Great Lakes Automotive Sales | Brighton, MI | greatlakesautomotivesales.com | 2 | 2 |
| Great Lakes Subaru | Findlay, OH | glakessubaru.com | 2 | 1 |
| Great Lakes Toyota | Findlay, OH | glakestoyota.com | 32 | 19 |
| Grogan's Towne Chrysler Jeep Dodge Ram | Toledo, OH | groganstownechryslerdodge.com | 1 | 0 |
| H&k Chevrolet Inc | Continental, OH | h-kchev.com | 1 | 1 |
| H&k Chevrolet Of Archbold Inc | Archbold, OH | christychevy.com | 1 | 1 |
| H&n Auto Sales | Wayne, MI | hnautosale.com | 1 | 0 |
| H4t Auto | Toledo, OH | h4tauto.com | 4 | 4 |
| Halleen Kia Of Sandusky | Sandusky, OH | kiasandusky.com | 5 | 2 |
| Harold Chevrolet | Angola, IN | haroldchevrolet.com | 2 | 2 |
| Hertz Car Sales Detroit, Mi | Detroit, MI | hertzcarsales.com | 10 | 2 |
| Hillside Motor Sales | Coldwater, MI | hillsidemotorsales.com | 5 | 5 |
| Hines Park Lincoln | Plymouth, MI | hinesparklincoln.com | 1 | 1 |
| Honda Of Grand Blanc | Grand Blanc, MI | hondaofgrandblanc.com | 7 | 5 |
| Huff Auto Group | Jackson, MI | huffautogroup.com | 3 | 1 |
| Hz Plainwell Ford | Plainwell, MI | hzplainwellford.com | 2 | 2 |
| Impressive Motorcars | Shelby Township, MI | impressivemotorcarsapproved.com | 1 | 0 |
| Integrity Automall | Tiffin, OH | integrityautomall.com | 4 | 2 |
| J & J Used Auto | Jackson, MI | jjusedautomi.com | 1 | 1 |
| J Brinks Motor Sales | Kentwood, MI | jbrinks.com | 1 | 0 |
| Jay's Chevrolet Gmc | Wauseon, OH | jayschevygmc.com | 2 | 2 |
| Jefferson Chevrolet | Detroit, MI | jeffersonchevrolet.com | 1 | 1 |
| Jeffrey Acura | Roseville, MI | jeffreyacura.com | 3 | 1 |
| Jeffrey Honda | Roseville, MI | jeffreyhonda.com | 7 | 4 |
| Jeffrey Kia | Roseville, MI | jeffreykia.com | 1 | 0 |
| Jenna Auto Sales | Roseville, MI | jennaautosales.com | 1 | 1 |
| Jim Causley Buick Gmc Truck | Clinton Township, MI | jimcausley.com | 1 | 1 |
| Jim Riehl's Friendly Automotive | Warren, MI | jimriehl.com | 5 | 3 |
| Jim Riehl's Friendly Honda | Clinton Township, MI | friendlyhonda.com | 9 | 8 |
| Jim White Honda | Maumee, OH | jimwhitehonda.com | 31 | 21 |
| Jim White Lexus Of Toledo | Toledo, OH | jimwhitelexustoledo.com | 16 | 13 |
| Jim White Toyota | Toledo, OH | jimwhitetoyota.com | 39 | 14 |
| Jmb Auto Sports | Flint, MI | jmbautosports.com | 1 | 1 |
| Joe Lunghamer Chevrolet | Waterford, MI | lunghamerchevy.com | 2 | 2 |
| Joe's Autos | Toledo, OH | joesautostoledo.com | 2 | 2 |
| Joy Rd Auto Sales Llc | Detroit, MI | joyrdautosales.com | 1 | 1 |
| Ken Ganley Hyundai | Norwalk, OH | kenganleyhyundainorwalk.com | 11 | 6 |
| Kia Of Canton | Canton, MI | kiaofcanton.com | 2 | 0 |
| Kia Of Lansing | Lansing, MI | kiaoflansing.com | 3 | 2 |
| Labadie Buick Gmc | Bay City, MI | labadiegm.com | 2 | 0 |
| Labadie Toyota | Bay City, MI | labadietoyota.com | 64 | 28 |
| Lafontaine Acura | Commerce Charter Township, MI | lafontaineacuracommerce.com | 2 | 1 |
| Lafontaine Automotive Group | Highland Charter Township, MI | familydeal.com | 7 | 4 |
| Lafontaine Buick Gmc Ann Arbor | Ann Arbor, MI | lafontainebuickgmcannarbor.com | 3 | 1 |
| Lafontaine Buick Gmc Dearborn | Dearborn, MI | lafontainebuickgmcdearborn.com | 2 | 2 |
| Lafontaine Buick Gmc Highland | Highland Charter Township, MI | lafontainegm.com | 2 | 0 |
| Lafontaine Chevrolet Dexter | Dexter, MI | dexterchevrolet.com | 1 | 1 |
| Lafontaine Chevrolet Plymouth | Plymouth, MI | lafontainechevroletplymouth.com | 2 | 1 |
| Lafontaine Chrysler Dodge Jeep Ram Lansing | Lansing, MI | lafontainecdjrlansing.com | 1 | 0 |
| Lafontaine Chrysler Dodge Jeep Ram Okemos | Okemos, MI | lafontainecdjrokemos.com | 1 | 0 |
| Lafontaine Ford Grand Blanc | Flint, MI | lafontaineford.com | 1 | 1 |
| Lafontaine Ford Lansing | Lansing, MI | lafontainefordlansing.com | 2 | 2 |
| Lafontaine Honda Dearborn | Dearborn, MI | lafontainehonda.com | 8 | 4 |
| Lafontaine Hyundai Commerce | Walled Lake, MI | lafontainehyundaicommerce.com | 2 | 1 |
| Lafontaine Hyundai Dearborn | Dearborn, MI | detroithyundai.com | 2 | 1 |
| Lafontaine Hyundai Livonia | Livonia, MI | lafontainehyundailivonia.com | 5 | 5 |
| Lafontaine Infiniti Ann Arbor | Ann Arbor, MI | lafontaineinfinitiannarbor.com | 1 | 0 |
| Lafontaine Kia Of Dearborn | Dearborn, MI | lafontainekia.com | 23 | 8 |
| Lafontaine Kia Ypsilanti | Ypsilanti, MI | lafontainekiaypsilanti.com | 14 | 9 |
| Lafontaine Lincoln Grand Blanc | Flint, MI | lafontainelincoln.com | 1 | 1 |
| Lafontaine Mazda Kalamazoo | Kalamazoo, MI | lafontainemazdakalamazoo.com | 1 | 0 |
| Lafontaine Mazda Livonia | Livonia, MI | lafontainemazdalivonia.com | 4 | 2 |
| Lafontaine Mitsubishi - Lansing | Lansing, MI | lafontainemitsubishilansing.com | 2 | 0 |
| Lafontaine Subaru | Commerce Charter Township, MI | lafontainesubaru.com | 2 | 1 |
| Lafontaine Toyota Dearborn | Dearborn, MI | lafontainetoyota.com | 10 | 2 |
| Lafontaine Volkswagen Dearborn | Dearborn, MI | lafontainevolkswagen.com | 2 | 1 |
| Lakeview Ford-lincoln Inc. | Battle Creek, MI | shoplakeviewford.com | 1 | 1 |
| Law Auto Sales | Wayne, MI | lawautosales.com | 3 | 2 |
| Lee's Auto Sales | Garden City, MI | leesautosales.net | 1 | 1 |
| Legend Motors Of Waterford | Waterford Township, MI | legendmotors.com | 1 | 1 |
| Les Stanford Chevrolet | Dearborn, MI | lesstanfordchevrolet.com | 1 | 1 |
| Lunghamer Buick Gmc Inc. | Waterford Township, MI | lunghamerbuickgmc.com | 1 | 1 |
| M-97 Auto | Warren, MI | m97auto.com | 1 | 1 |
| Macomb Automotive Group | New Haven, MI | macombauto.com | 2 | 0 |
| Mark Crist Motorsports | Angola, IN | markcristmotorsports.com | 2 | 2 |
| Mathews Ford Sandusky | Sandusky, OH | mathewsford.com | 6 | 6 |
| Matick Toyota | Macomb, MI | maticktoyota.com | 46 | 22 |
| Maxx Loans | Adrian, MI | maxx.loans | 7 | 1 |
| Mazda Direct Preowned | Fostoria, OH | mazdadirect.net | 1 | 1 |
| Mcdonald Chevrolet | Millington, MI | mcdonaldchevy.com | 1 | 1 |
| Mcdonald Chevrolet Inc | Marlette, MI | mcdonaldchevymarlette.com | 1 | 1 |
| Mcdonald Kia | Saginaw, MI | mcdonaldkia.com | 2 | 1 |
| Meade Lexus Of Lakeside | Utica, MI | lexusoflakeside.com | 24 | 12 |
| Meade Lexus Of Southfield | Southfield, MI | lexusofsouthfield.com | 25 | 15 |
| Mega Motors Group | Redford Charter Township, MI | megamotorsgroup.net | 1 | 1 |
| Mercedes-benz Of Ann Arbor | Ann Arbor, MI | mercedesofannarbor.com | 1 | 1 |
| Mercedes-benz Of Kalamazoo | Kalamazoo, MI | mercedesbenzofkalamazoo.com | 1 | 1 |
| Mercedes-benz Of Okemos | Okemos, MI | mercedesbenzofokemos.com | 5 | 3 |
| Mercedes-benz Of Rochester | Rochester Hills, MI | mbrochester.com | 1 | 1 |
| Mercedes-benz Of St. Clair Shores | St. Clair Shores, MI | mercedesbenzofstclairshores.com | 3 | 2 |
| Metro Auto Broker | Inkster, MI | metroautobrokerllc.com | 1 | 1 |
| Metro Toyota | Kalamazoo, MI | metro-toyota.com | 59 | 33 |
| Metro Wholesale Outlet | Clinton Township, MI | metrowholesaleoutlet.com | 3 | 3 |
| Michigan Auto Sales Llc | Kalamazoo, MI | michiganautosales.net | 2 | 0 |
| Milnes Chevrolet | Imlay City, MI | milneschevy.com | 2 | 1 |
| Monster Motors Jackson, MI | Michigan Center, MI | monstermotors.com | 1 | 0 |
| Montcalm Auto Sales, Llc. | Pontiac, MI | montcalmautosales.com | 6 | 5 |
| Moran Chevrolet | Clinton Township, MI | moranchevrolet.com | 1 | 1 |
| Moran Chevrolet Clinton Township | Clinton Township, MI | moranchevrolet.com | 1 | 0 |
| Motor Car Export | Brighton, MI | motorcarexport.com | 1 | 1 |
| Motor City Mini | Southfield, MI | motorcitymini.com | 2 | 1 |
| Motorcars Of Lansing | Lansing, MI | motorcarsonline.com | 6 | 1 |
| Next Auto | Mount Clemens, MI | nextautomi.com | 1 | 1 |
| Nice Car Company | Ottawa Lake, MI | nicecarcompany.com | 2 | 1 |
| Nissan Of Canton | Canton, MI | nissanofcanton.com | 2 | 0 |
| Nissan Of Macomb | Clinton Township, MI | nissanofmacomb.com | 1 | 0 |
| North Oakland Motors | Waterford Township, MI | dynamicautocredit.com | 1 | 1 |
| Northend Auto Service Llc | Saginaw, MI | northendautosr.com | 1 | 1 |
| O.k. Automart | Lansing, MI | okautomart.net | 1 | 0 |
| Old 27 Trading Company | DeWitt, MI | old27trading.com | 1 | 1 |
| Page Honda Bloomfield | Bloomfield Hills, MI | pagehondabloomfield.com | 30 | 17 |
| Page Toyota | Southfield, MI | pagetoyota.com | 49 | 27 |
| Pat Milliken Ford | Redford Charter Township, MI | patmillikenford.com | 1 | 0 |
| Phantom Motors | Pontiac, MI | phantommotorsmi.com | 1 | 1 |
| Plymouth Auto Sales | Livonia, MI | plymouthautosales.com | 1 | 1 |
| Porsche Detroit North | Shelby Township, MI | detroitnorth.porsche.com | 2 | 1 |
| Porsche Grand Rapids | Grand Rapids, MI | grandrapids.porsche.com | 1 | 1 |
| Portage Motor Sales Inc. | Portage, MI | portagemotorsales.net | 1 | 1 |
| Price Pro | Maumee, OH | pricepro.co | 2 | 1 |
| Prime Carz Auto Llc | Detroit, MI | primecarzauto.com | 1 | 1 |
| Prime Motorz | Warren, MI | primemotorz.com | 1 | 1 |
| Promax Auto Group Llc | Redford Charter Township, MI | promaxautomi.com | 1 | 0 |
| Pure Honda Ferndale | Ferndale, MI | purehondami.com | 25 | 12 |
| R&r Car Company | Mount Clemens, MI | rrcarcompany.com | 1 | 1 |
| Randy Wise Auto | Flint, MI | randywiseauto.com | 6 | 4 |
| Randy Wise Hyundai | Flint, MI | randywisehyundai.com | 4 | 3 |
| Randy Wise Toyota | Grand Blanc, MI | randywisetoyota.com | 51 | 25 |
| Reineke Ford Inc. | Fostoria, OH | reinekefamily.com | 1 | 1 |
| Reineke Ford Lincoln Inc. | Findlay, OH | reinekefordfindlay.com | 1 | 1 |
| Reineke Honda | Findlay, OH | reinekehonda.com | 12 | 8 |
| Reineke Lincoln Of Findlay | Findlay, OH | reinekelincolnfindlay.com | 1 | 0 |
| Rightway Auto Sales | Springfield, MI | rightway.com | 31 | 21 |
| Rite Track Auto Sales - Wayne | Wayne, MI | ritetrackauto.com | 1 | 1 |
| Road Runner Auto Sales | Wayne, MI | roadrunnerautosmi.com | 7 | 4 |
| Road Runner Auto Sales Taylor | Taylor, MI | roadrunnerauto.co | 2 | 2 |
| Rocket Auto Sales & Service | Farmington Hills, MI | rocketautosalesandservice.com | 1 | 1 |
| Royal Car Center Inc | Detroit, MI | royalcarcenterinc.com | 3 | 3 |
| Royal Car Center Inc | Detroit, MI | royalcarscenter.com | 1 | 1 |
| Royal Motors | Toledo, OH | royalmotorstoledo.com | 1 | 1 |
| Royal Oak Ford | Royal Oak, MI | royaloakfordsales.com | 1 | 1 |
| Salem Auto Group | Lincoln Park, MI | salemautogroup.com | 1 | 1 |
| Sbs Motors | Kentwood, MI | sbs-motors.com | 1 | 1 |
| Schuster's Auto Sales | Perrysburg, OH | schustersautosales.com | 1 | 1 |
| Seeko Auto Sales | Flint, MI | seekoautosales.com | 1 | 1 |
| Seeley Auto Sales | St. Louis, MI | seeleycars.com | 1 | 1 |
| Seelye Kia Of Kalamazoo | Kalamazoo, MI | seelyekiakalamazoo.com | 3 | 2 |
| Serra Auto Campus | Okemos, MI | serraautocampus.com | 2 | 1 |
| Serra Chevrolet Southfield | Southfield, MI | serrachevrolet.com | 1 | 1 |
| Serra Ford Farmington Hills | Farmington Hills, MI | serrafordfarmingtonhills.com | 1 | 1 |
| Serra Honda Brighton | Brighton, MI | serrahondabrighton.com | 18 | 8 |
| Serra Kia | Washington, MI | driveserrakia.com | 1 | 1 |
| Serra Lexus Lansing | Okemos, MI | serralexuslansing.com | 15 | 7 |
| Serra Mazda Brighton | Brighton, MI | serramazdabrighton.com | 2 | 1 |
| Serra Saginaw Automotive | Saginaw, MI | serrasaginaw.com | 6 | 2 |
| Serra Toyota Of Saginaw | Saginaw, MI | serratoyotasaginaw.com | 34 | 17 |
| Sesi Mazda | Ann Arbor, MI | sesimazda.com | 1 | 1 |
| Seymour Ford | Jackson, MI | seymourford.net | 1 | 1 |
| Shaheen Cadillac | Lansing, MI | shaheencadillac.com | 1 | 0 |
| Shaheen Chevrolet | Lansing, MI | shaheenchevrolet.com | 4 | 3 |
| Shaheen Motorz, Llc. | Detroit, MI | shaheenmotorz.com | 2 | 1 |
| Shea Buick Gmc | Flint Township, MI | sheabuickgmc.com | 4 | 3 |
| Showcase Auto Sales | Chesaning, MI | showcaseautosalesllc.com | 2 | 2 |
| Showcase Mitsubishi | Bay City, MI | showcasemitsubishi.com | 1 | 1 |
| Skalnek Ford Inc | Orion Township, MI | skalnekford.com | 1 | 0 |
| Sky Auto Sales | Detroit, MI | skyautosales.us | 1 | 0 |
| Skyline Auto | Detroit, MI | skylineautomi.com | 1 | 1 |
| Snyder Buick Gmc | Napoleon, OH | snydergm.com | 1 | 0 |
| Southfield Quality Cars | Detroit, MI | southfieldqualitycars.com | 1 | 1 |
| Southfield Quality Cars | Detroit, MI | sqcauto.com | 1 | 0 |
| Southgate Honda | Southgate, MI | southgatehonda.com | 11 | 8 |
| Southgate Lincoln | Southgate, MI | southgatelincoln.com | 1 | 1 |
| Spartan Toyota | Lansing, MI | spartantoyota.com | 85 | 48 |
| Stallion Motors Llc | Wayne, MI | stallionmotorsllc.com | 2 | 1 |
| Star Lincoln | Southfield, MI | starlincoln.com | 1 | 0 |
| Sterling Auto Sale Llc | Sterling Heights, MI | sterlingautosalellc.com | 1 | 1 |
| Stewart Allen Motors Llc | Dundee, MI | stewartallenusedcars.com | 1 | 0 |
| Stillwell Ford | Hillsdale, MI | stillwellford.com | 1 | 0 |
| Stripes Auto Sales | Livonia, MI | stripesautosales.com | 1 | 1 |
| Stykemain Chevrolet | Paulding, OH | stykemainchevy.com | 2 | 1 |
| Subaru Of Ann Arbor | Ann Arbor, MI | subaruofannarbor.com | 2 | 0 |
| Suburban Buick Gmc Of Troy | Troy, MI | suburbanbuickgmcoftroy.com | 2 | 0 |
| Suburban Chevrolet Of Ann Arbor | Ann Arbor, MI | suburbanchevroletofannarbor.com | 6 | 4 |
| Suburban Chrysler Dodge Jeep Ram Of Ann Arbor | Ann Arbor, MI | suburbanchryslerdodgejeepramofannarbor.com | 1 | 1 |
| Suburban Chrysler Dodge Jeep Ram Of Troy | Troy, MI | suburbanchryslerdodgejeepramoftroy.com | 1 | 1 |
| Suburban Ford Of Romeo | Washington, MI | suburbanfordofromeo.com | 1 | 1 |
| Suburban Ford Of Sterling Heights | Sterling Heights, MI | suburbanfordofsterlingheights.com | 2 | 2 |
| Suburban Ford Of Waterford | Waterford Township, MI | suburbanfordofwaterford.com | 2 | 1 |
| Suburban Honda | Farmington Hills, MI | suburbanhonda.com | 4 | 1 |
| Suburban Hyundai | Troy, MI | suburbanhyundai.com | 11 | 8 |
| Suburban Mazda Of Troy | Troy, MI | suburbanmazdaoftroy.com | 1 | 0 |
| Suburban Toyota Of Farmington Hills | Farmington Hills, MI | suburbantoyotaoffarmingtonhills.com | 54 | 26 |
| Suburban Toyota Of Troy | Troy, MI | suburbantoyotaoftroy.com | 30 | 12 |
| Suburban Volkswagen Of Farmington Hills | Farmington Hills, MI | suburbanvwoffarmingtonhills.com | 1 | 0 |
| Summit Place Kia | Auburn Hills, MI | summitplacekiaauburnhills.com | 12 | 7 |
| Summit Place Kia East | Clinton Township, MI | summitplacekiaeast.com | 11 | 4 |
| Sundance Chevrolet | Grand Ledge, MI | sundancechevyranch.com | 3 | 1 |
| Sunset Motors | Detroit, MI | sunsetmotorsmi.com | 1 | 0 |
| Sunshine Toyota | Springfield, MI | sunshinetoyota.com | 35 | 19 |
| Supreme Motor Groups | Detroit, MI | suprememotorgroups.com | 2 | 1 |
| Szott Ford | Holly, MI | szottford.com | 1 | 0 |
| Szott M-59 Toyota | Waterford Township, MI | szottm59toyota.com | 46 | 22 |
| T&c Auto Exchange Llc | Clinton Township, MI | tandcautoexchange.com | 1 | 1 |
| Tamaroff Honda | Southfield, MI | tamaroffhonda.com | 23 | 15 |
| Taylor Ford | Taylor, MI | shoptaylorford.com | 1 | 0 |
| Taylor Hyundai Of Findlay | Findlay, OH | taylorhyundaifindlay.com | 7 | 5 |
| Taylor Hyundai Of Perrysburg | Perrysburg, OH | taylorhyundaiperrysburg.com | 6 | 4 |
| Taylor Hyundai Of Toledo | Toledo, OH | taylorhyundaitoledo.com | 5 | 4 |
| Taylor Kia Of Findlay | Findlay, OH | taylorkiafindlay.com | 2 | 1 |
| Taylor Kia Of Toledo | Toledo, OH | taylorkiatoledo.com | 1 | 1 |
| Tcf Auto Wholesale Llc | Oak Park, MI | tcfautowholesale.com | 1 | 1 |
| Team One Chevrolet | Charlotte, MI | teamonebuickgmc.com | 1 | 0 |
| Telegraph Motors | Southfield, MI | telegraph-motors.com | 2 | 1 |
| Terc Automotive | Kendallville, IN | tercautomotive.com | 1 | 1 |
| Terry Henricks Chrysler Dodge Jeep Ram | Archbold, OH | terryhenrickschryslerdodge.com | 1 | 0 |
| Terry Henricks Ford | Archbold, OH | terryhenricksford.com | 1 | 0 |
| Thayer Cdjr | Bowling Green, OH | thayercdjr.com | 1 | 1 |
| Thayer Chevrolet | Bowling Green, OH | thayerchevrolet.com | 1 | 1 |
| Thayer Ford | Bowling Green, OH | thayerford.com | 3 | 2 |
| Thayer Group | Bowling Green, OH | thayerbg.com | 3 | 0 |
| Thayer Honda | Bowling Green, OH | thayerhonda.com | 9 | 3 |
| Thayer Toyota | Bowling Green, OH | thayertoyota.com | 6 | 5 |
| The Bengal Auto Sales Llc | Hamtramck, MI | thebengalauto.com | 4 | 3 |
| The Manni Collection | Mount Clemens, MI | themannicollection.com | 1 | 1 |
| Thelen Honda | Bay City, MI | thelenhondabaycity.com | 13 | 12 |
| Thelen Subaru | Bay City, MI | thelensubaru.com | 1 | 0 |
| Thumb Auto & Rv Llc | Caro, MI | thumbautorv.net | 1 | 1 |
| Tiffin Ford Lincoln Inc | Tiffin, OH | tiffinford.com | 1 | 1 |
| Toledo Auto Group | Toledo, OH | autogrouptoledo.com | 2 | 1 |
| Tom's Discount Auto Sales | Flint, MI | tomsdiscountautosales.com | 1 | 0 |
| Tony Serra Highland Nissan | Highland Township, MI | tonyserrahighlandnissan.com | 3 | 3 |
| Toyota Of Ann Arbor | Ann Arbor, MI | toyotaofannarbor.com | 72 | 33 |
| Troy Honda | Troy, MI | troyhonda.com | 11 | 6 |
| Turbo Motors | Taylor, MI | turbomotors.com | 1 | 0 |
| Twins Auto Sales | Redford Charter Township, MI | twinsautosales.com | 5 | 4 |
| Twins Chrysler Dodge Jeep Ram | Wayland, MI | twinscdjr.com | 13 | 7 |
| Us Auto Sales | Garden City, MI | usautosalesmi.com | 1 | 1 |
| Usa Auto Sales Inc | Redford Charter Township, MI | usautosalesinc.com | 5 | 5 |
| Van Dyke Motors Inc | Utica, MI | vandykemotorsinc.com | 1 | 1 |
| Varsity Ford | Ann Arbor, MI | varsityford.com | 1 | 0 |
| Vehicle City Motors | Flint, MI | vehiclecitysales.com | 5 | 5 |
| Vic Canever Chevrolet Inc | Fenton, MI | viccaneverchevy.com | 1 | 0 |
| Vicksburg Chrysler Dodge Jeep Ram | Vicksburg, MI | vicksburgpreowned.com | 1 | 1 |
| Victory Automotive Group | Ann Arbor, MI | victoryautomotivegroup.com | 15 | 3 |
| Victory Chevrolet | Milan, MI | victorychevymilan.com | 1 | 0 |
| Victory Honda Ann Arbor | Ann Arbor, MI | victoryhondaannarbor.com | 31 | 19 |
| Victory Honda Monroe | Monroe, MI | victorymonroe.com | 14 | 10 |
| Victory Honda Of Plymouth | Plymouth, MI | victoryplymouth.com | 26 | 15 |
| Victory Motors Lake Orion | Lake Orion, MI | victorymotorssuperstore.com | 1 | 1 |
| Victory Motors Royal Oak | Royal Oak, MI | victorymotors-royaloak.com | 1 | 1 |
| Victory Toyota Of Canton | Canton, MI | victorytoyotacanton.com | 55 | 30 |
| Victoryautospecials.com | Detroit, MI | victoryautospecials.com | 77 | 40 |
| Vip Motor Sales | Hazel Park, MI | vipmotorsales.net | 1 | 1 |
| Vizachero Motors | Wyandotte, MI | myvizacheromotors.com | 1 | 1 |
| Volvo Cars Of Perrysburg | Perrysburg, OH | volvoofperrysburg.com | 1 | 0 |
| Wes Financial Auto | Dearborn Heights, MI | wesfinancialauto.com | 1 | 1 |
| White Family Dealerships | Sylvania, OH | whitecars.com | 1 | 0 |
| Williams Brothers Dodge Chrysler Jeep Ram | Dundee, MI | williamsbrothersdundee.com | 1 | 1 |
| Williams Hyundai | Lansing, MI | lansinghyundai.com | 3 | 0 |
| Wilson Ford Of Saginaw | Saginaw, MI | wilsonfordsaginaw.com | 1 | 0 |
| X Drive Auto Sales Inc. | Dearborn Heights, MI | xdriveautosales.com | 1 | 0 |
| Xyz Motors | Grand Rapids, MI | xyzmotors.net | 1 | 1 |
| Yark Automotive Group | Toledo, OH | yarkauto.com | 21 | 16 |
| Yark Chevrolet | Perrysburg, OH | yarkchevrolet.com | 1 | 1 |
| Yark Chrysler Jeep Dodge Ram | Toledo, OH | yarkchryslerjeepdodgeram.com | 4 | 1 |
| Yark Mazda | Toledo, OH | yarkmazda.com | 1 | 0 |
| Yark Toyota | Maumee, OH | yarktoyota.com | 59 | 28 |
| Zeigler Automotive Group | Kalamazoo, MI | zeigler.com | 2 | 1 |
| Zeigler Chrysler Dodge Jeep Ram of Kalamazoo | Kalamazoo, MI | hzkalamazoocdjr.com | 1 | 1 |
| Zeigler Chrysler Dodge Jeep Ram Of Plainwell | Plainwell, MI | hzplainwell.com | 1 | 0 |
| Zeigler Ford Of Lowell | Lowell, MI | hzlowell.com | 6 | 1 |
| Zeigler Honda | Kalamazoo, MI | zeiglerhondakalamazoo.com | 1 | 1 |
| Zenson Motors | Garrett, IN | zensonmotors.com | 1 | 1 |
| Zolinski Auto Sales Llc | Saginaw, MI | zolinskiautosales.com | 1 | 0 |

## Dealers whose listings link through an online retailer (16 rows)

| Dealer | City, ST | Website | Listings | Active |
|---|---|---|---:|---:|
| Bmw Of Ann Arbor | Ann Arbor, MI | driveway.com | 2 | 2 |
| Carmax Grand Rapids (kentwood) | Kentwood, MI | carmax.com | 14 | 3 |
| Mercedes-Benz Of Ann Arbor | Ann Arbor, MI | driveway.com | 1 | 1 |
| Porsche Novi | Novi, MI | driveway.com | 1 | 0 |
| Suburban Buick Gmc Of Troy | Troy, MI | driveway.com | 1 | 1 |
| Suburban Cadillac Of Plymouth | Plymouth, MI | driveway.com | 1 | 1 |
| Suburban Ford Of Ferndale | Ferndale, MI | driveway.com | 2 | 1 |
| Suburban Ford Of Sterling Heights | Sterling Heights, MI | driveway.com | 2 | 2 |
| Suburban Ford Of Troy | Troy, MI | driveway.com | 1 | 1 |
| Suburban Ford Of Waterford | Waterford Township, MI | driveway.com | 1 | 1 |
| Suburban Honda | Farmington Hills, MI | driveway.com | 17 | 13 |
| Suburban Hyundai | Troy, MI | driveway.com | 5 | 2 |
| Suburban Mazda Of Troy | Troy, MI | driveway.com | 2 | 1 |
| Suburban Toyota Of Farmington Hills | Farmington Hills, MI | driveway.com | 18 | 16 |
| Suburban Toyota Of Troy | Troy, MI | driveway.com | 6 | 3 |
| Suburban Volvo Cars | Troy, MI | driveway.com | 2 | 2 |

Private-seller ads (kbb.com, autotrader.com, craigslist) were in the app too; they are left out of this list.
