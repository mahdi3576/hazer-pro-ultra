import React from 'react';
import { I18nManager, ScrollView, StatusBar, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { defaultTheme, themes } from './theme/themes';

I18nManager.allowRTL(true);
I18nManager.forceRTL(true);

const theme = themes[defaultTheme];

function MetricCard({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <View style={styles.metric}>
      <Text style={styles.metricLabel}>{label}</Text>
      <Text style={styles.metricValue}>{value}</Text>
      <Text style={styles.metricHint}>{hint}</Text>
    </View>
  );
}

export default function App() {
  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar barStyle="light-content" backgroundColor={theme.background} />
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.header}>
          <View>
            <Text style={styles.eyebrow}>CONTROL CENTER</Text>
            <Text style={styles.title}>HAZER <Text style={styles.titleAccent}>PRO</Text></Text>
            <Text style={styles.subtitle}>مرکز مدیریت هوشمند</Text>
          </View>
          <View style={styles.statusPill}>
            <View style={styles.statusDot} />
            <Text style={styles.statusText}>آماده</Text>
          </View>
        </View>

        <View style={styles.hero}>
          <Text style={styles.heroEyebrow}>HAZER MOBILE</Text>
          <Text style={styles.heroTitle}>همه‌چیز تحت کنترل توست.</Text>
          <Text style={styles.heroBody}>نسخه موبایل HAZER در حال آماده‌سازی است. این نسخه پایه رابط کاربری و سیستم تم‌ها را فراهم می‌کند.</Text>
          <View style={styles.heroLine} />
          <Text style={styles.heroFoot}>نسخه توسعه‌ای ۰.۱.۰</Text>
        </View>

        <Text style={styles.sectionTitle}>نمای کلی</Text>
        <View style={styles.metrics}>
          <MetricCard label="گروه‌ها" value="—" hint="هنوز متصل نشده" />
          <MetricCard label="نظرسنجی‌ها" value="—" hint="هنوز متصل نشده" />
        </View>

        <Text style={styles.sectionTitle}>ماژول‌ها</Text>
        {[
          ['مدیریت گروه‌ها', 'افزودن و سازمان‌دهی گروه‌ها'],
          ['مدیریت نظرسنجی', 'قوانین انتخاب و تأیید دستی'],
          ['زمان‌بندی', 'برنامه‌ریزی فعالیت‌ها'],
          ['گزارش‌ها و رویدادها', 'تاریخچه و آمار عملکرد'],
          ['اعلان‌ها', 'مرکز اعلان داخل برنامه']
        ].map(([title, detail]) => (
          <View key={title} style={styles.row}>
            <View style={styles.rowIcon}><Text style={styles.rowIconText}>✦</Text></View>
            <View style={styles.rowCopy}>
              <Text style={styles.rowTitle}>{title}</Text>
              <Text style={styles.rowDetail}>{detail}</Text>
            </View>
            <Text style={styles.chevron}>‹</Text>
          </View>
        ))}
        <Text style={styles.footer}>HAZER PRO ULTRA  •  DESIGNED FOR CONTROL</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.background },
  content: { padding: 22, paddingBottom: 36 },
  header: { flexDirection: 'row-reverse', justifyContent: 'space-between', alignItems: 'center', marginBottom: 26 },
  eyebrow: { color: theme.accent, fontSize: 10, letterSpacing: 2, fontWeight: '700', textAlign: 'right' },
  title: { color: theme.text, fontSize: 29, fontWeight: '900', letterSpacing: 1, textAlign: 'right' },
  titleAccent: { color: theme.accent },
  subtitle: { color: theme.muted, fontSize: 13, marginTop: 2, textAlign: 'right' },
  statusPill: { flexDirection: 'row-reverse', alignItems: 'center', gap: 7, backgroundColor: theme.surface, borderColor: theme.border, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 30 },
  statusDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: '#34D399' },
  statusText: { color: theme.text, fontSize: 11, fontWeight: '600' },
  hero: { backgroundColor: theme.surface, borderRadius: 22, borderWidth: 1, borderColor: theme.border, padding: 22, marginBottom: 28, overflow: 'hidden' },
  heroEyebrow: { color: theme.accent, fontSize: 10, fontWeight: '800', letterSpacing: 2, textAlign: 'right' },
  heroTitle: { color: theme.text, fontSize: 22, fontWeight: '800', textAlign: 'right', marginTop: 13 },
  heroBody: { color: theme.muted, fontSize: 13, lineHeight: 23, textAlign: 'right', marginTop: 9 },
  heroLine: { height: 2, width: 58, backgroundColor: theme.accent, alignSelf: 'flex-end', marginTop: 20, borderRadius: 2 },
  heroFoot: { color: theme.muted, fontSize: 10, marginTop: 12, textAlign: 'right' },
  sectionTitle: { color: theme.text, fontSize: 16, fontWeight: '800', textAlign: 'right', marginBottom: 13 },
  metrics: { flexDirection: 'row-reverse', gap: 12, marginBottom: 28 },
  metric: { flex: 1, backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border, borderRadius: 17, padding: 16 },
  metricLabel: { color: theme.muted, fontSize: 12, textAlign: 'right' },
  metricValue: { color: theme.text, fontSize: 25, fontWeight: '800', textAlign: 'right', marginTop: 8 },
  metricHint: { color: theme.muted, fontSize: 10, textAlign: 'right', marginTop: 4 },
  row: { flexDirection: 'row-reverse', alignItems: 'center', backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border, borderRadius: 15, padding: 14, marginBottom: 9 },
  rowIcon: { width: 36, height: 36, borderRadius: 12, backgroundColor: theme.background, alignItems: 'center', justifyContent: 'center', marginLeft: 12 },
  rowIconText: { color: theme.accent, fontSize: 17 },
  rowCopy: { flex: 1 },
  rowTitle: { color: theme.text, textAlign: 'right', fontWeight: '700', fontSize: 13 },
  rowDetail: { color: theme.muted, textAlign: 'right', fontSize: 10, marginTop: 4 },
  chevron: { color: theme.muted, fontSize: 24, marginRight: 8 },
  footer: { color: theme.muted, opacity: 0.65, fontSize: 9, textAlign: 'center', letterSpacing: 1.5, marginTop: 25 }
});