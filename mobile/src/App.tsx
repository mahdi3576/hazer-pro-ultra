import React, { useEffect, useState } from 'react';
import { ActivityIndicator, I18nManager, Pressable, StatusBar, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import * as SecureStore from 'expo-secure-store';
import { api, SessionUser } from './api/client';
import AuthScreen from './screens/AuthScreen';
import DashboardScreen from './screens/DashboardScreen';
import ResourceManager from './components/ResourceManager';
import SettingsScreen from './screens/SettingsScreen';
import { defaultTheme, themes, ThemeId } from './theme/themes';

I18nManager.allowRTL(true);
I18nManager.forceRTL(true);

type Tab='home'|'groups'|'polls'|'schedules'|'rules'|'logs'|'settings';
const tabs:{id:Tab;label:string;icon:string}[]=[
 {id:'home',label:'خانه',icon:'⌂'},{id:'groups',label:'گروه‌ها',icon:'◫'},
 {id:'polls',label:'نظرسنجی',icon:'▤'},{id:'schedules',label:'زمان‌بندی',icon:'◷'},
 {id:'rules',label:'قوانین',icon:'◇'},{id:'logs',label:'گزارش‌ها',icon:'≋'},
 {id:'settings',label:'تنظیمات',icon:'⚙'}
];

export default function App(){
 const [user,setUser]=useState<SessionUser|null>(null);
 const [loading,setLoading]=useState(true);
 const [tab,setTab]=useState<Tab>('home');
 const [themeId,setThemeId]=useState<ThemeId>(defaultTheme);
 const theme=themes[themeId];

 useEffect(()=>{
  let alive=true;
  (async()=>{
   try{
    const saved=await SecureStore.getItemAsync('hazer.theme');
    if(saved&&saved in themes&&alive)setThemeId(saved as ThemeId);
    const token=await api.getToken();
    if(token){const current=await api.me();if(alive)setUser(current);}
   }catch{await api.clearToken();}
   finally{if(alive)setLoading(false);}
  })();
  return()=>{alive=false;};
 },[]);

 const signOut=async()=>{await api.clearToken();setUser(null);setTab('home');};
 const selectTheme=async(id:ThemeId)=>{setThemeId(id);await SecureStore.setItemAsync('hazer.theme',id);};
 if(loading)return <SafeAreaView style={[styles.loading,{backgroundColor:theme.background}]}><ActivityIndicator size="large" color={theme.accent}/><Text style={{color:theme.muted,marginTop:12}}>در حال آماده‌سازی HAZER…</Text></SafeAreaView>;
 if(!user)return <AuthScreen theme={theme} onAuthenticated={async()=>{try{setUser(await api.me());}catch{await signOut();}}}/>;

 let screen:React.ReactNode;
 if(tab==='home')screen=<DashboardScreen key="home" theme={theme} user={user}/>;
 else if(tab==='settings')screen=<SettingsScreen theme={theme} themeId={themeId} onTheme={selectTheme} onSignOut={signOut} user={user}/>;
 else screen=<ResourceManager key={tab} resource={tab} theme={theme}/>;

 return <SafeAreaView style={[styles.safe,{backgroundColor:theme.background}]}>
  <StatusBar barStyle={themeId==='platinum'||themeId==='arctic-minimal'?'dark-content':'light-content'} backgroundColor={theme.background}/>
  <View style={styles.topbar}><View><Text style={[styles.brand,{color:theme.text}]}>HAZER <Text style={{color:theme.accent}}>PRO</Text></Text><Text style={[styles.topSub,{color:theme.muted}]}>ULTRA CONTROL CENTER</Text></View><View style={[styles.online,{borderColor:theme.border,backgroundColor:theme.surface}]}><View style={styles.dot}/><Text style={{color:theme.text,fontSize:10}}>آنلاین</Text></View></View>
  <View style={styles.screen}>{screen}</View>
  <View style={[styles.nav,{backgroundColor:theme.surface,borderColor:theme.border}]}>
   {tabs.map(item=><Pressable key={item.id} onPress={()=>setTab(item.id)} style={[styles.navItem,tab===item.id&&{backgroundColor:theme.background}]}><Text style={{fontSize:18,color:tab===item.id?theme.accent:theme.muted}}>{item.icon}</Text><Text style={{fontSize:9,fontWeight:tab===item.id?'900':'600',color:tab===item.id?theme.text:theme.muted}}>{item.label}</Text></Pressable>)}
  </View>
 </SafeAreaView>
}
const styles=StyleSheet.create({
 safe:{flex:1},loading:{flex:1,alignItems:'center',justifyContent:'center'},topbar:{height:62,paddingHorizontal:18,flexDirection:'row-reverse',alignItems:'center',justifyContent:'space-between'},brand:{fontSize:19,fontWeight:'900',letterSpacing:1},topSub:{fontSize:8,letterSpacing:1.6,marginTop:1},online:{flexDirection:'row-reverse',alignItems:'center',gap:7,borderWidth:1,borderRadius:20,paddingHorizontal:10,paddingVertical:7},dot:{width:6,height:6,borderRadius:4,backgroundColor:'#34D399'},screen:{flex:1},nav:{flexDirection:'row-reverse',borderTopWidth:1,paddingTop:7,paddingBottom:5,paddingHorizontal:3,justifyContent:'space-around'},navItem:{flex:1,minHeight:48,borderRadius:10,alignItems:'center',justifyContent:'center',gap:2}
});
