import React, { useState } from 'react';
import { Alert, KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { api } from '../api/client';
import type { HazerTheme } from '../theme/themes';

export default function AuthScreen({theme,onAuthenticated}:{theme:HazerTheme;onAuthenticated:(token:string)=>void}) {
 const [mode,setMode]=useState<'login'|'register'>('login');
 const [email,setEmail]=useState(''); const [password,setPassword]=useState(''); const [name,setName]=useState('');
 const [busy,setBusy]=useState(false); const [resetOpen,setResetOpen]=useState(false); const [resetEmail,setResetEmail]=useState(''); const [resetToken,setResetToken]=useState(''); const [newPassword,setNewPassword]=useState(''); const [resetStep,setResetStep]=useState<'email'|'token'>('email');
 const submit=async()=>{
  if(!email.trim()||!password){Alert.alert('اطلاعات ناقص','ایمیل و گذرواژه را وارد کنید.');return;}
  if(mode==='register'&&password.length<10){Alert.alert('گذرواژه ضعیف','گذرواژه باید حداقل ۱۰ نویسه داشته باشد.');return;}
  try{
   setBusy(true);
   const result=mode==='login'?await api.login(email.trim(),password):await api.register(email.trim(),password,name.trim());
   await api.saveToken(result.access_token); onAuthenticated(result.access_token);
  }catch(e){Alert.alert('ورود ناموفق',e instanceof Error?e.message:'ارتباط با سرور برقرار نشد.');}
  finally{setBusy(false);}
 };
 const sendReset=async()=>{if(!resetEmail.trim())return;try{setBusy(true);await api.forgotPassword(resetEmail.trim());setResetStep('token');Alert.alert('درخواست ثبت شد','اگر حسابی با این ایمیل وجود داشته باشد، توکن بازیابی به ایمیل ارسال می‌شود.');}catch(e){Alert.alert('خطا',e instanceof Error?e.message:'خطا');}finally{setBusy(false);}};
 const submitNewPassword=async()=>{if(resetToken.length<32||newPassword.length<10){Alert.alert('اطلاعات نامعتبر','توکن بازیابی و گذرواژه حداقل ۱۰ نویسه‌ای را وارد کنید.');return;}try{setBusy(true);await api.resetPassword(resetToken,newPassword);setResetOpen(false);setResetStep('email');setResetToken('');setNewPassword('');Alert.alert('انجام شد','گذرواژه تغییر کرد؛ اکنون وارد حساب شوید.');}catch(e){Alert.alert('بازیابی ناموفق',e instanceof Error?e.message:'توکن نامعتبر یا منقضی شده است.');}finally{setBusy(false);}};
 return <KeyboardAvoidingView behavior={Platform.OS==='ios'?'padding':undefined} style={[styles.root,{backgroundColor:theme.background}]}>
  <View style={styles.brand}><Text style={[styles.logo,{color:theme.text}]}>HAZER <Text style={{color:theme.accent}}>PRO</Text></Text><Text style={[styles.tag,{color:theme.muted}]}>کنترل هوشمند، در دستان تو</Text></View>
  <View style={[styles.card,{backgroundColor:theme.surface,borderColor:theme.border}]}>
   <Text style={[styles.title,{color:theme.text}]}>{mode==='login'?'خوش برگشتی':'ساخت حساب کاربری'}</Text>
   <Text style={[styles.caption,{color:theme.muted}]}>{mode==='login'?'برای ورود به فضای کاری خود وارد شوید.':'اولین حساب ثبت‌شده مدیر اولیه سامانه خواهد بود.'}</Text>
   {mode==='register'&&<TextInput value={name} onChangeText={setName} placeholder="نام نمایشی" placeholderTextColor={theme.muted} textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border}]}/>}
   <TextInput value={email} onChangeText={setEmail} placeholder="ایمیل" placeholderTextColor={theme.muted} autoCapitalize="none" keyboardType="email-address" textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border}]}/>
   <TextInput value={password} onChangeText={setPassword} placeholder="گذرواژه (حداقل ۱۰ نویسه)" placeholderTextColor={theme.muted} secureTextEntry textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border}]}/>
   <Pressable disabled={busy} onPress={submit} style={[styles.submit,{backgroundColor:theme.primary}]}><Text style={styles.submitText}>{busy?'در حال بررسی…':mode==='login'?'ورود امن':'ثبت‌نام'}</Text></Pressable>
   <Pressable onPress={()=>setMode(mode==='login'?'register':'login')} style={styles.switch}><Text style={{color:theme.accent}}>{mode==='login'?'حساب نداری؟ ثبت‌نام':'قبلاً حساب ساخته‌ای؟ ورود'}</Text></Pressable>
   <Pressable onPress={()=>{setResetEmail(email);setResetStep('email');setResetOpen(true);}} style={styles.switch}><Text style={{color:theme.muted,fontSize:12}}>فراموشی گذرواژه</Text></Pressable>
  </View>
  <Text style={[styles.foot,{color:theme.muted}]}>اتصال امن به HAZER Cloud API</Text>
  <Modal visible={resetOpen} transparent animationType="fade" onRequestClose={()=>setResetOpen(false)}><View style={styles.modalBackdrop}><View style={[styles.modalCard,{backgroundColor:theme.surface,borderColor:theme.border}]}><Text style={[styles.title,{color:theme.text}]}>بازیابی گذرواژه</Text>{resetStep==='email'?<TextInput value={resetEmail} onChangeText={setResetEmail} placeholder="ایمیل حساب" placeholderTextColor={theme.muted} autoCapitalize="none" keyboardType="email-address" textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border,marginTop:16}]}/>:<><TextInput value={resetToken} onChangeText={setResetToken} placeholder="توکن ارسال‌شده به ایمیل" placeholderTextColor={theme.muted} autoCapitalize="none" textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border,marginTop:16}]}/><TextInput value={newPassword} onChangeText={setNewPassword} placeholder="گذرواژه جدید (حداقل ۱۰ نویسه)" placeholderTextColor={theme.muted} secureTextEntry textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border}]}/></>}<Pressable onPress={resetStep==='email'?sendReset:submitNewPassword} disabled={busy} style={[styles.submit,{backgroundColor:theme.primary}]}><Text style={styles.submitText}>{busy?'در حال پردازش…':resetStep==='email'?'ارسال توکن بازیابی':'ثبت گذرواژه جدید'}</Text></Pressable><Pressable onPress={()=>setResetOpen(false)} style={styles.switch}><Text style={{color:theme.muted}}>انصراف</Text></Pressable></View></View></Modal>
 </KeyboardAvoidingView>
}
const styles=StyleSheet.create({root:{flex:1,justifyContent:'center',padding:24},brand:{alignItems:'center',marginBottom:28},logo:{fontSize:30,fontWeight:'900',letterSpacing:1},tag:{fontSize:12,marginTop:6},card:{borderWidth:1,borderRadius:22,padding:20},title:{fontSize:21,fontWeight:'900',textAlign:'right'},caption:{fontSize:12,textAlign:'right',marginTop:7,marginBottom:20,lineHeight:20},input:{borderWidth:1,borderRadius:12,minHeight:48,paddingHorizontal:13,marginBottom:12,fontSize:13},submit:{height:48,borderRadius:12,alignItems:'center',justifyContent:'center',marginTop:4},submitText:{color:'#fff',fontWeight:'900'},switch:{alignItems:'center',paddingTop:16},foot:{textAlign:'center',fontSize:10,marginTop:20},modalBackdrop:{flex:1,backgroundColor:'rgba(0,0,0,.7)',justifyContent:'center',padding:24},modalCard:{borderWidth:1,borderRadius:18,padding:18}});
