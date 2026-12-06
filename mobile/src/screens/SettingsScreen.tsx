import React, { useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
import { api, SessionUser } from '../api/client';
import { themes, ThemeId, HazerTheme } from '../theme/themes';

export default function SettingsScreen({theme,themeId,onTheme,onSignOut,user}:{theme:HazerTheme;themeId:ThemeId;onTheme:(id:ThemeId)=>void;onSignOut:()=>void;user:SessionUser}) {
 const [busy,setBusy]=useState(false);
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
 const backup=async()=>{try{setBusy(true);const data=await api.exportBackup();Alert.alert('نسخه پشتیبان آماده است',JSON.stringify(data).slice(0,700)+'…');}catch(e){Alert.alert('خطا',e instanceof Error?e.message:'خطا');}finally{setBusy(false);}};
 return <ScrollView contentContainerStyle={styles.wrap}>
  <Text style={[styles.title,{color:theme.text}]}>تنظیمات</Text>
  <Text style={[styles.section,{color:theme.text}]}>ظاهر برنامه</Text>
  <View style={styles.themeGrid}>{Object.values(themes).map(item=><Pressable key={item.id} onPress={()=>onTheme(item.id)} style={[styles.theme,{backgroundColor:item.surface,borderColor:themeId===item.id?theme.accent:item.border,borderWidth:themeId===item.id?2:1}]}><View style={[styles.swatch,{backgroundColor:item.primary}]}/><View style={[styles.swatch,{backgroundColor:item.accent}]}/><Text style={[styles.themeName,{color:item.text}]}>{item.name}</Text>{themeId===item.id&&<Text style={{color:item.accent,fontSize:10}}>انتخاب‌شده</Text>}</Pressable>)}</View>
  <Text style={[styles.section,{color:theme.text}]}>اعلان‌ها و پشتیبان‌گیری</Text>
  <Action title="ثبت این دستگاه برای اعلان پوش" detail="نیازمند EAS project ID و اعتبارنامه‌های اعلان پلتفرم" onPress={setupPush} theme={theme} disabled={busy}/>
  <Action title="ارسال اعلان آزمایشی" detail="ارسال از طریق درگاه Expo Push" onPress={testPush} theme={theme} disabled={busy}/>
  <Action title="تهیه نسخه پشتیبان" detail="نمایش JSON خروجی حساب کاربری" onPress={backup} theme={theme} disabled={busy}/>
  <Text style={[styles.section,{color:theme.text}]}>حساب کاربری</Text>
  <View style={[styles.account,{backgroundColor:theme.surface,borderColor:theme.border}]}><Text style={[styles.accountText,{color:theme.text}]}>{user.email}</Text><Text style={[styles.muted,{color:theme.muted}]}>{user.role==='admin'?'مدیر اولیه':'کاربر عادی'}</Text></View>
  <Action title="خروج از حساب" detail="توکن ورود از دستگاه پاک می‌شود." onPress={onSignOut} theme={theme} danger/>
  <Text style={[styles.footer,{color:theme.muted}]}>HAZER PRO ULTRA · MOBILE 0.2</Text>
 </ScrollView>
}
function Action({title,detail,onPress,theme,danger,disabled}:{title:string;detail:string;onPress:()=>void;theme:HazerTheme;danger?:boolean;disabled?:boolean}){
 return <Pressable disabled={disabled} onPress={onPress} style={[styles.action,{backgroundColor:theme.surface,borderColor:theme.border}]}><Text style={{color:danger?'#F87171':theme.text,fontSize:13,fontWeight:'800',textAlign:'right'}}>{title}</Text><Text style={{color:theme.muted,fontSize:10,textAlign:'right',marginTop:5}}>{detail}</Text></Pressable>
}
const styles=StyleSheet.create({wrap:{padding:18,paddingBottom:38},title:{fontSize:23,fontWeight:'900',textAlign:'right',marginBottom:22},section:{fontSize:15,fontWeight:'900',textAlign:'right',marginTop:8,marginBottom:12},themeGrid:{flexDirection:'row-reverse',flexWrap:'wrap',gap:9,marginBottom:22},theme:{width:'48%',minHeight:86,borderRadius:14,padding:11,justifyContent:'center'},swatch:{width:16,height:16,borderRadius:8,marginLeft:5},themeName:{fontSize:11,fontWeight:'800',textAlign:'right',marginTop:8},action:{borderWidth:1,borderRadius:14,padding:15,marginBottom:9,minHeight:62,justifyContent:'center'},account:{borderWidth:1,borderRadius:14,padding:15},accountText:{fontSize:13,fontWeight:'800',textAlign:'right'},muted:{fontSize:11,textAlign:'right',marginTop:5},footer:{fontSize:9,textAlign:'center',marginTop:24,letterSpacing:1}});
