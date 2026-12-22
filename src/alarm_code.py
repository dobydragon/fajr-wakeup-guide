CODE = {}

CODE["gradle"] = r'''
// app/build.gradle.kts
android {
    defaultConfig { minSdk = 27 }   // Android 8.1+
}
dependencies {
    implementation("com.batoulapps.adhan:adhan:1.2.1")   // Fajr calculation
}
'''

CODE["manifest"] = r'''
<!-- AndroidManifest.xml -->
<uses-permission android:name="android.permission.USE_EXACT_ALARM" />
<uses-permission android:name="android.permission.SCHEDULE_EXACT_ALARM"
    android:maxSdkVersion="32" />
<uses-permission android:name="android.permission.USE_FULL_SCREEN_INTENT" />
<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
<uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED" />

<application ...>
    <activity android:name=".AlarmActivity"
        android:exported="false"
        android:excludeFromRecents="true" />

    <receiver android:name=".AlarmReceiver" android:exported="false" />

    <receiver android:name=".BootReceiver" android:exported="true">
        <intent-filter>
            <action android:name="android.intent.action.BOOT_COMPLETED" />
            <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            <action android:name="android.intent.action.TIME_SET" />
            <action android:name="android.intent.action.TIMEZONE_CHANGED" />
        </intent-filter>
    </receiver>
</application>
'''

CODE["scheduler"] = r'''
// FajrScheduler.kt
object FajrScheduler {

    fun scheduleNext(context: Context) {
        val am = context.getSystemService(AlarmManager::class.java)
        if (Build.VERSION.SDK_INT >= 31 && !am.canScheduleExactAlarms()) return

        val ring = PendingIntent.getBroadcast(
            context, 0, Intent(context, AlarmReceiver::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val open = PendingIntent.getActivity(
            context, 1, Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)

        // the strongest alarm type in Android (same as the clock app)
        am.setAlarmClock(AlarmManager.AlarmClockInfo(nextFajr(context), open), ring)
    }

    private fun nextFajr(context: Context): Long {
        val prefs = context.getSharedPreferences("fajr", Context.MODE_PRIVATE)
        val coords = Coordinates(
            prefs.getFloat("lat", 30.0444f).toDouble(),  // default: Cairo
            prefs.getFloat("lng", 31.2357f).toDouble())
        val offset = prefs.getInt("offsetMin", 0) * 60_000L  // + after, - before
        val params = CalculationMethod.EGYPTIAN.parameters

        val day = Calendar.getInstance()
        val now = System.currentTimeMillis()
        repeat(3) {  // today, tomorrow, ...
            val times = PrayerTimes(coords, DateComponents.from(day.time), params)
            val fajr = times.fajr.time + offset
            if (fajr > now + 60_000) return fajr
            day.add(Calendar.DAY_OF_YEAR, 1)
        }
        error("no Fajr found")
    }
}
'''

CODE["receiver"] = r'''
// AlarmReceiver.kt
const val CHANNEL_ID = "fajr_alarm_v1"
const val ALARM_ID = 1

class AlarmReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        showRinging(context)
        FajrScheduler.scheduleNext(context)  // schedule tomorrow
    }

    private fun showRinging(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)

        val sound = Uri.parse("android.resource://${context.packageName}/${R.raw.fajr}")
        val alarmAudio = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_ALARM)  // rings even on silent
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()
        val channel = NotificationChannel(
            CHANNEL_ID, "Fajr alarm", NotificationManager.IMPORTANCE_HIGH)
        channel.setSound(sound, alarmAudio)
        nm.createNotificationChannel(channel)

        val screen = PendingIntent.getActivity(
            context, 2, Intent(context, AlarmActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

        val n = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_alarm)
            .setContentTitle("Fajr")
            .setContentText("Wake up for prayer")
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setFullScreenIntent(screen, true)  // opens AlarmActivity
            .setContentIntent(screen)
            .setOngoing(true)
            .setTimeoutAfter(10 * 60_000L)  // stops by itself after 10 min
            .build()
        n.flags = n.flags or Notification.FLAG_INSISTENT  // repeat sound until dismissed
        nm.notify(ALARM_ID, n)
    }
}
'''

CODE["activity"] = r'''
// AlarmActivity.kt
class AlarmActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)  // show over the lock screen
        setTurnScreenOn(true)  // wake the screen up
        setContentView(R.layout.activity_alarm)  // big text + "I'm awake" button

        findViewById<Button>(R.id.awake).setOnClickListener {
            getSystemService(NotificationManager::class.java)
                .cancel(ALARM_ID)  // this stops the sound
            finish()
        }
    }
}
'''

CODE["boot"] = r'''
// BootReceiver.kt
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        FajrScheduler.scheduleNext(context)  // reboot, app update, time change
    }
}
'''

CODE["main"] = r'''
// MainActivity.kt
class MainActivity : ComponentActivity() {

    private val cities = mapOf(  // name to (lat, lng)
        "Cairo" to (30.0444 to 31.2357),
        "Alexandria" to (31.2001 to 29.9187),
        "Mansoura" to (31.0409 to 31.3785),
        "Assiut" to (27.1783 to 31.1859),
        "Aswan" to (24.0889 to 32.8998),
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // ... your UI: show `cities`, and on tap call saveCity(lat, lng)

        if (Build.VERSION.SDK_INT >= 33)  // Android 13+
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)

        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 34 && !nm.canUseFullScreenIntent())
            startActivity(Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT,
                Uri.parse("package:$packageName")))  // explain to the user first

        FajrScheduler.scheduleNext(this)  // every time the app opens
    }

    private fun saveCity(lat: Double, lng: Double) {
        getSharedPreferences("fajr", MODE_PRIVATE).edit()
            .putFloat("lat", lat.toFloat())
            .putFloat("lng", lng.toFloat())
            .apply()
        FajrScheduler.scheduleNext(this)
    }
}
'''

CODE["adb"] = r'''
adb shell dumpsys alarm | grep -A 3 com.your.app  # is the alarm scheduled?
adb shell dumpsys battery unplug  # pretend unplugged
adb shell dumpsys deviceidle force-idle  # force Doze (deep sleep)
adb shell dumpsys deviceidle unforce  # back to normal
adb shell dumpsys battery reset
adb reboot  # test BootReceiver
'''

CODE["flutter"] = r'''
// Flutter: the Android settings of the ringing notification
const details = AndroidNotificationDetails(
  'fajr_alarm_v1', 'Fajr alarm',
  importance: Importance.max,
  priority: Priority.max,
  category: AndroidNotificationCategory.alarm,
  fullScreenIntent: true,  // opens the alarm screen
  audioAttributesUsage: AudioAttributesUsage.alarm,  // rings on silent
  sound: RawResourceAndroidNotificationSound('fajr'),
  additionalFlags: Int32List.fromList([4]),  // 4 = FLAG_INSISTENT
  timeoutAfter: 10 * 60 * 1000,  // stop after 10 min
);
// then: zonedSchedule(..., androidScheduleMode: AndroidScheduleMode.alarmClock)
'''
