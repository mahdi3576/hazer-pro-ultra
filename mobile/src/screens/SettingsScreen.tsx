import React, { useEffect, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';
import * as Sharing from 'expo-sharing';
import { api, SessionUser } from '../api/client';
import { themes, ThemeId, HazerTheme } from '../theme/themes';

type Notice = {id:number;title:string;body:string;read:boolean;created_at:string};

export default function SettingsScreen({theme,themeId,onTheme,onSignOut,user}:{theme:HazerTheme;themeId:ThemeId;onTheme:(id:ThemeId)=>void;onSignOut:()=>void;user:SessionUser}) {
 const [busy,setBusy]=useState(false);
 const [notices,setNotices]=useState<Notice[]>([]);
 const [syncStatus,setSyncStatus]=useState<{updated_at:string|null;groups:number;rules:number;schedules:number}|null>(null);
 const loadNotices=async()=>{try{setNotices(await api.notifications());}catch{}};
 const refreshSync=async()=>{try{const result=await api.desktopSyncStatus();setSyncStatus({updated_at:result.updated_at,groups:result.groups,rules:result.rules,schedules:result.schedules});}catch(e){Alert.alert('همگام‌سازی',e instanceof Error?e.message:'دریافت وضعیت ناموفق بود');}};
 useEffect(()=>{loadNotices();refreshSync();},[]);
 const setupPush=async()=>{
  if(!Device.isDevice){Alert.alert('دستگاه واقعی لازم است','ثبت اعلان پوش روی شبیه‌ساز کامل نیست.');return;}
  try{
   setBusy(true);
   let permission=await Notifications.getPermissionsAsync();
   if(!permission.granted) permission=await Notifications.requestPermissionsAsync();
   if(!permission.granted) throw new Error('اجازه اعلان صادر نشد');
   const projectId=Constants.expoConfig?.extra?.eas?.projectId;
   if(!projectId||String(projectId).startsWith('[')) throw new Error('ابتدا پروژه را با EAS راه‌اندازی و projectId را در app.json ثبت کنید.');
   const token=(await Notifications.getExpoPushTokenAsync({projectId})).data;
   await api.registerDevice(token,Device.osName?.toLowerCase()==='ios'?'ios':'android');
   Alert.alert('انجام شد','این دستگاه برای دریافت اعلان ثبت شد.');
  }catch(e){Alert.alert('ثبت اعلان ناموفق',e instanceof Error?e.message:'خطا');}
  finally{setBusy(false);}
 };
 const testPush=async()=>{try{setBusy(true);await api.testPush();Alert.alert('درخواست ارسال شد','وضعیت تحویل را روی دستگاه بررسی کنید.');}catch(e){Alert.alert('ارسال ناموفق',e instanceof Error?e.message:'خطا');}finally{setBusy(false);}};
 const backup=async()=>{
  try{
   setBusy(true);
   const data=await api.exportBackup();
   const uri=(FileSystem.cacheDirectory||'')+`hazer-backup-${Date.now()}.json`;
   await FileSystem.writeAsStringAsync(uri,JSON.stringify(data,null,2),{encoding:FileSystem.EncodingType.UTF8});
   if(await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri,{mimeType:'application/json',dialogTitle:'ذخیره نسخه پشتیبان HAZER'});
   else Alert.alert('نسخه پشتیبان ساخته شد',uri);
  }catch(e){Alert.alert('خطا',e instanceof Error?e.message:'خطا در تهیه نسخه پشتیبان');}
  finally{setBusy(false);}
 };
 const restore=async()=>{
  try{
   const picked=await DocumentPicker.getDocumentAsync({type:['application/json','text/json'],copyToCacheDirectory:true});
   if(picked.canceled||!picked.assets?.[0])return;
   setBusy(true);
   const raw=await FileSystem.readAsStringAsync(picked.assets[0].uri,{encoding:FileSystem.EncodingType.UTF8});
   const parsed=JSON.parse(raw);
   const result=await api.importBackup(parsed);
   Alert.alert('بازیابی انجام شد',JSON.stringify(result.created||result));
  }catch(e){Alert.alert('بازیابی ناموفق',e instanceof Error?e.message:'فایل معتبر نیست.');}
  finally{setBusy(false);}
 };
 const markRead=async(id:number)=>{try{await api.markNotificationRead(id);await loadNotices();}catch(e){Alert.alert('خطا',e instanceof Error?e.message:'خطا');}};
 return <ScrollView contentContainerStyle={styles.wrap}>
  <Text style={[styles.title,{color:theme.text}]}>تنظیمات</Text>
  <Text style={[styles.section,{color:theme.text}]}>ظاهر برنامه</Text>
  <View style={styles.themeGrid}>{Object.values(themes).map(item=><Pressable key={item.id} onPress={()=>onTheme(item.id)} style={[styles.theme,{backgroundColor:item.surface,borderColor:themeId===item.id?theme.accent:item.border,borderWidth:themeId===item.id?2:1}]}><View style={styles.swatches}><View style={[styles.swatch,{backgroundColor:item.primary}]}/><View style={[styles.swatch,{backgroundColor:item.accent}]}/></View><Text style={[styles.themeName,{color:item.text}]}>{item.name}</Text>{themeId===item.id&&<Text style={{color:item.accent,fontSize:10,textAlign:'right'}}>انتخاب‌شده</Text>}</Pressable>)}</View>
  <Text style={[styles.section,{color:theme.text}]}>همگام‌سازی دسکتاپ و موبایل</Text>
  <View style={[styles.account,{backgroundColor:theme.surface,borderColor:theme.border,marginBottom:10}]}>
   <Text style={[styles.accountText,{color:theme.text}]}>وضعیت فضای ابری مشترک</Text>
   <Text style={[styles.muted,{color:theme.muted}]}>{syncStatus? `گروه‌ها: ${syncStatus.groups} · قوانین: ${syncStatus.rules} · زمان‌بندی‌ها: ${syncStatus.schedules}`:'برای دریافت وضعیت، بررسی را بزنید.'}</Text>
   <Text style={[styles.muted,{color:theme.muted}]}>{syncStatus?.updated_at?`آخرین Snapshot دسکتاپ: ${new Date(syncStatus.updated_at).toLocaleString('fa-IR')}`:'هنوز Snapshot دسکتاپی ثبت نشده است.'}</Text>
  </View>
  <Action title="بررسی آخرین اطلاعات مشترک" detail="اطلاعات گروه‌ها و قوانین ذخیره‌شده در API را تازه‌سازی می‌کند." onPress={refreshSync} theme={theme} disabled={busy}/>
  <Text style={[styles.section,{color:theme.text}]}>مرکز اعلان‌ها</Text>
  {notices.length===0?<Text style={[styles.muted,{color:theme.muted}]}>اعلان جدیدی ندارید.</Text>:notices.map(n=><Pressable key={n.id} onPress={()=>!n.read&&markRead(n.id)} style={[styles.action,{backgroundColor:theme.surface,borderColor:theme.border}]}><Text style={{color:theme.text,fontSize:13,fontWeight:'800',textAlign:'right'}}>{n.title}{n.read?'':'  • جدید'}</Text><Text style={{color:theme.muted,fontSize:11,textAlign:'right',marginTop:5}}>{n.body}</Text></Pressable>)}
  <Text style={[styles.section,{color:theme.text}]}>اعلان پوش و پشتیبان‌گیری</Text>
  <Action title="ثبت این دستگاه برای اعلان پوش" detail="نیازمند EAS project ID و اعتبارنامه‌های اعلان پلتفرم" onPress={setupPush} theme={theme} disabled={busy}/>
  <Action title="ارسال اعلان آزمایشی" detail="ارسال از طریق درگاه Expo Push" onPress={testPush} theme={theme} disabled={busy}/>
  <Action title="خروجی گرفتن از نسخه پشتیبان" detail="ساخت فایل JSON و بازکردن پنجره اشتراک‌گذاری" onPress={backup} theme={theme} disabled={busy}/>
  <Action title="بازیابی از فایل پشتیبان" detail="انتخاب فایل JSON و واردکردن داده‌ها در حساب" onPress={restore} theme={theme} disabled={busy}/>
  <Text style={[styles.section,{color:theme.text}]}>حساب کاربری</Text>
  <View style={[styles.account,{backgroundColor:theme.surface,borderColor:theme.border}]}><Text style={[styles.accountText,{color:theme.text}]}>{user.email}</Text><Text style={[styles.muted,{color:theme.muted}]}>{user.role==='admin'?'مدیر اولیه':'کاربر عادی'}</Text></View>
  <Action title="خروج از حساب" detail="توکن ورود از دستگاه پاک می‌شود." onPress={onSignOut} theme={theme} danger/>
  <Text style={[styles.footer,{color:theme.muted}]}>HAZER PRO ULTRA · MOBILE 0.2</Text>
 </ScrollView>
}
function Action({title,detail,onPress,theme,danger,disabled}:{title:string;detail:string;onPress:()=>void;theme:HazerTheme;danger?:boolean;disabled?:boolean}){
 return <Pressable disabled={disabled} onPress={onPress} style={[styles.action,{backgroundColor:theme.surface,borderColor:theme.border,opacity:disabled ? 0.6 : 1}]}><Text style={{color:danger?'#F87171':theme.text,fontSize:13,fontWeight:'800',textAlign:'right'}}>{title}</Text><Text style={{color:theme.muted,fontSize:10,textAlign:'right',marginTop:5}}>{detail}</Text></Pressable>
}
const styles=StyleSheet.create({wrap:{padding:18,paddingBottom:38},title:{fontSize:23,fontWeight:'900',textAlign:'right',marginBottom:22},section:{fontSize:15,fontWeight:'900',textAlign:'right',marginTop:8,marginBottom:12},themeGrid:{flexDirection:'row-reverse',flexWrap:'wrap',gap:9,marginBottom:22},theme:{width:'48%',minHeight:86,borderRadius:14,padding:11,justifyContent:'center'},swatches:{flexDirection:'row-reverse'},swatch:{width:16,height:16,borderRadius:8,marginLeft:5},themeName:{fontSize:11,fontWeight:'800',textAlign:'right',marginTop:8},action:{borderWidth:1,borderRadius:14,padding:15,marginBottom:9,minHeight:62,justifyContent:'center'},account:{borderWidth:1,borderRadius:14,padding:15},accountText:{fontSize:13,fontWeight:'800',textAlign:'right'},muted:{fontSize:11,textAlign:'right',marginTop:5},footer:{fontSize:9,textAlign:'center',marginTop:24,letterSpacing:1}});
